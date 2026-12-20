"""Tests for file upload with all supported formats: TXT, MD, DOCX, DOC, PDF

This module tests the upload endpoint (/v1/rag/upload) with various file formats.
Existing tests in test_rag_*.py cover vector store internals but not the HTTP upload endpoint
with real file formats. This adds format-specific integration tests.

User instruction: "Add automated tests for TXT, MD, DOCX, DOC and PDF."
"""

import tempfile
import os
import io
import zipfile
from xml.sax.saxutils import escape
from types import SimpleNamespace
import pytest
from starlette.testclient import TestClient

from app.main import app
from app.vectorstore.manager import VectorStoreManager
from app.vectorstore.config import VectorStoreConfig
from app.plugins.manager import PluginManager
from app.settings.service import SettingsService


def _docx_bytes(*paragraphs):
    body = ''.join(
        f'<w:p><w:r><w:t>{escape(text)}</w:t></w:r></w:p>'
        for text in paragraphs
    )
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f'<w:body>{body}</w:body></w:document>'
    )
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('word/document.xml', document)
    return output.getvalue()


@pytest.fixture
def client():
    """Create test client with initialized vector store and plugin manager."""
    tmpdir = tempfile.mkdtemp()
    os.environ['SOVEREIGN_LOG_LEVEL'] = 'ERROR'

    client = TestClient(app)

    # Initialize vector store
    cfg = VectorStoreConfig(
        index_path=os.path.join(tmpdir, 'vectors'),
        embedding_dimension=384,
        index_type='Flat',
    )
    vs = VectorStoreManager(config=cfg)
    vs.initialize()

    app.state.vector_store = vs

    # Initialize plugin manager
    app.state.settings_service = SettingsService()
    pm = PluginManager(settings_service=app.state.settings_service)
    import asyncio
    asyncio.run(pm.load_plugins())
    app.state.plugin_manager = pm

    yield client

    # Cleanup
    vs.shutdown()


def test_txt_upload_and_query(client):
    """Test .txt file upload and retrieval."""
    txt_content = b'SovereignAI is a portable offline AI compute platform. It supports FullRAM and LayerStream engines.'
    response = client.post('/v1/rag/upload', files={'file': ('test.txt', txt_content, 'text/plain')})
    assert response.status_code == 200
    data = response.json()
    assert data['status'] == 'success'
    assert data['filename'] == 'test.txt'
    assert data['chunks'] > 0

    # Query the uploaded document
    query_response = client.post('/v1/rag/query', json={'query': 'What is SovereignAI?', 'top_k': 3})
    assert query_response.status_code == 200
    results = query_response.json()['results']
    assert len(results) > 0
    assert 'SovereignAI' in results[0]['text']


def test_md_upload_and_query(client):
    """Test .md file upload and retrieval."""
    md_content = b'# SovereignAI\n\n**SovereignAI** is a portable offline AI compute platform.\n\n## Engines\n\n- FullRAM\n- LayerStream'
    response = client.post('/v1/rag/upload', files={'file': ('test.md', md_content, 'text/markdown')})
    assert response.status_code == 200
    data = response.json()
    assert data['status'] == 'success'
    assert data['filename'] == 'test.md'

    # Query the uploaded document
    query_response = client.post('/v1/rag/query', json={'query': 'What engines does SovereignAI support?', 'top_k': 3})
    assert query_response.status_code == 200
    results = query_response.json()['results']
    assert len(results) > 0
    assert 'FullRAM' in results[0]['text'] or 'LayerStream' in results[0]['text']


def test_docx_upload_and_query(client):
    """Test .docx file upload and retrieval."""
    content = _docx_bytes(
        'SovereignAI is a portable offline AI compute platform.',
        'It supports dual inference engines: FullRAM and LayerStream.',
        'FullRAM loads all model weights into RAM for fast inference.',
        'LayerStream does layer-by-layer inference with disk swapping.',
    )

    response = client.post('/v1/rag/upload', files={'file': ('test.docx', content, 'application/vnd.openxmlformats-officedocument.wordprocessingml.document')})
    assert response.status_code == 200
    data = response.json()
    assert data['status'] == 'success'
    assert data['filename'] == 'test.docx'

    # Query the uploaded document
    query_response = client.post('/v1/rag/query', json={'query': 'What is FullRAM?', 'top_k': 3})
    assert query_response.status_code == 200
    results = query_response.json()['results']
    assert len(results) > 0
    assert 'FullRAM' in results[0]['text']


def test_legacy_doc_upload_uses_optional_antiword(client, monkeypatch):
    """Verify legacy DOC bytes are routed through the configured converter."""
    import app.documents.extraction as extraction

    monkeypatch.setattr(extraction.shutil, "which", lambda name: "antiword" if name == "antiword" else None)

    def fake_run(args, **kwargs):
        with open(args[1], "rb") as source:
            assert source.read().startswith(bytes.fromhex("D0CF11E0A1B11AE1"))
        return SimpleNamespace(returncode=0, stdout=b"Extracted legacy Word text.")

    monkeypatch.setattr(extraction.subprocess, "run", fake_run)
    legacy_doc = bytes.fromhex("D0CF11E0A1B11AE1") + b"\x00" * 64
    response = client.post(
        '/v1/rag/upload',
        files={'file': ('test.doc', legacy_doc, 'application/msword')},
    )
    assert response.status_code == 200
    assert response.json()['filename'] == 'test.doc'
    assert response.json()['chunks'] > 0


def test_doc_extension_rejects_ooxml_signature(client):
    """A renamed DOCX is not reported as successfully parsed legacy .doc."""
    response = client.post(
        '/v1/rag/upload',
        files={'file': ('test.doc', _docx_bytes('This is a DOCX, not a legacy DOC.'), 'application/msword')},
    )
    assert response.status_code == 400
    assert 'signature' in response.json()['error']['message'].lower()


def test_pdf_upload_and_query(client):
    """Test .pdf file upload and retrieval with actual text content."""
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject({
        NameObject('/Type'): NameObject('/Font'),
        NameObject('/Subtype'): NameObject('/Type1'),
        NameObject('/BaseFont'): NameObject('/Helvetica'),
    })
    font_ref = writer._add_object(font)
    fonts = DictionaryObject({NameObject('/F1'): font_ref})
    page[NameObject('/Resources')] = DictionaryObject({NameObject('/Font'): fonts})
    stream = DecodedStreamObject()
    stream.set_data(
        b'BT /F1 12 Tf 72 720 Td '
        b'(SovereignAI is a portable offline AI compute platform. It supports FullRAM and LayerStream engines.) Tj '
        b'( FullRAM loads all model weights into RAM for fast inference.) Tj '
        b'( LayerStream does layer-by-layer inference with disk swapping for low-memory systems.) Tj ET'
    )
    page[NameObject('/Contents')] = writer._add_object(stream)
    pdf_buffer = io.BytesIO()
    writer.write(pdf_buffer)
    pdf_bytes = pdf_buffer.getvalue()

    # Write to temp file for upload
    with tempfile.NamedTemporaryFile(suffix='.pdf', delete=False) as f:
        f.write(pdf_bytes)
        temp_path = f.name

    try:
        with open(temp_path, 'rb') as f:
            response = client.post('/v1/rag/upload', files={'file': ('test.pdf', f, 'application/pdf')})
        assert response.status_code == 200
        data = response.json()
        assert data['status'] == 'success'
        assert data['filename'] == 'test.pdf'

        # Query the uploaded document
        query_response = client.post('/v1/rag/query', json={'query': 'What is LayerStream?', 'top_k': 3})
        assert query_response.status_code == 200
        results = query_response.json()['results']
        assert len(results) > 0
        assert 'LayerStream' in results[0]['text']
        assert '[Page 1]' in results[0]['text']  # PDF plugin adds page markers
    finally:
        os.unlink(temp_path)


def test_large_file_rejection(client):
    """Test that files over 50MB are rejected."""
    large_content = b'x' * (51 * 1024 * 1024)  # 51MB
    response = client.post('/v1/rag/upload', files={'file': ('large.txt', large_content, 'text/plain')})
    assert response.status_code == 413
    # Error is wrapped in OpenAI-compatible format
    error_msg = response.json().get('error', {}).get('message', '').lower()
    assert 'too large' in error_msg


def test_invalid_file_type_rejection(client):
    """Test that unsupported file types are rejected."""
    response = client.post('/v1/rag/upload', files={'file': ('test.exe', b'binary', 'application/octet-stream')})
    assert response.status_code == 400
    error_msg = response.json().get('error', {}).get('message', '').lower()
    assert 'unsupported file type' in error_msg


def test_upload_rejects_mime_and_signature_mismatch(client):
    wrong_mime = client.post(
        '/v1/rag/upload',
        files={'file': ('notes.txt', b'valid text', 'application/pdf')},
    )
    assert wrong_mime.status_code == 400
    assert 'content type' in wrong_mime.json()['error']['message'].lower()

    invalid_pdf = client.post(
        '/v1/rag/upload',
        files={'file': ('notes.pdf', b'not a PDF', 'application/pdf')},
    )
    assert invalid_pdf.status_code == 400
    assert 'signature' in invalid_pdf.json()['error']['message'].lower()


def test_empty_file_rejection(client):
    """Test that empty files are rejected."""
    response = client.post('/v1/rag/upload', files={'file': ('empty.txt', b'', 'text/plain')})
    assert response.status_code == 422
    error_msg = response.json().get('error', {}).get('message', '').lower()
    assert 'no text could be extracted' in error_msg


def test_pdf_blank_page_rejection(client):
    """Test that blank/image-only PDFs are rejected."""
    from pypdf import PdfWriter
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    pdf_bytes = io.BytesIO()
    writer.write(pdf_bytes)
    pdf_bytes.seek(0)

    response = client.post('/v1/rag/upload', files={'file': ('blank.pdf', pdf_bytes.read(), 'application/pdf')})
    assert response.status_code == 422
    error_msg = response.json().get('error', {}).get('message', '').lower()
    assert 'no text could be extracted' in error_msg


def test_duplicate_upload_idempotent(client):
    """Test that uploading the same content twice returns the same document ID."""
    txt_content = b'Duplicate test content for idempotency check.'
    response1 = client.post('/v1/rag/upload', files={'file': ('dup.txt', txt_content, 'text/plain')})
    assert response1.status_code == 200
    doc_id1 = response1.json()['document_id']

    response2 = client.post('/v1/rag/upload', files={'file': ('dup2.txt', txt_content, 'text/plain')})
    assert response2.status_code == 200
    doc_id2 = response2.json()['document_id']

    # Same content should produce same document ID (content-hash based)
    assert doc_id1 == doc_id2