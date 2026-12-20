"""Fast tests for POST /v1/files and chat file_ids injection."""

import asyncio
import base64
import io
import sys
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.api.chat import _trim_history
from app.files.images import analyze_with_vision
from app.files.store import FileStore
from app.main import app


SECRET_TXT = "SECRET-TXT-7419"
SECRET_DOCX = "SECRET-DOCX-2851"
SECRET_PDF = "SECRET-PDF-3690"
SECRET_IMG = "SECRET-IMG-4402"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    store = FileStore(db_path=tmp_path / "test_files.db", uploads_dir=tmp_path / "uploads")
    app.state.file_store = store
    app.state.vector_store = None
    app.state.settings_service = None
    app.state.active_engine = None
    app.state.active_model = None
    app.state.active_mode = None
    monkeypatch.setattr("app.files.images.find_vision_model", lambda: None)
    yield TestClient(app)
    app.state.active_engine = None
    app.state.active_model = None


def _docx_bytes(paragraphs=(), table_rows=()):
    from docx import Document

    document = Document()
    for text in paragraphs:
        document.add_paragraph(text)
    if table_rows:
        table = document.add_table(rows=len(table_rows), cols=len(table_rows[0]))
        for r, row in enumerate(table_rows):
            for c, value in enumerate(row):
                table.cell(r, c).text = value
    output = io.BytesIO()
    document.save(output)
    return output.getvalue()


def _pdf_bytes(text: str) -> bytes:
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    font_ref = writer._add_object(font)
    fonts = DictionaryObject({NameObject("/F1"): font_ref})
    page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): fonts})
    stream = DecodedStreamObject()
    stream.set_data(f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("latin-1"))
    page[NameObject("/Contents")] = writer._add_object(stream)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def _blank_pdf_bytes() -> bytes:
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def _image_bytes(fmt: str = "PNG", suffix: str = "png") -> bytes:
    output = io.BytesIO()
    Image.new("RGB", (32, 16), "white").save(output, format=fmt)
    return output.getvalue()


def _upload(client, name, content, content_type="application/octet-stream"):
    return client.post("/v1/files", files={"file": (name, content, content_type)})


def test_txt_upload_extracts_and_persists(client, tmp_path):
    response = _upload(client, "notes.txt", f"hello {SECRET_TXT}".encode(), "text/plain")
    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "text"
    assert body["chars"] > 0
    assert SECRET_TXT in body["preview"]
    record = app.state.file_store.get(body["file_id"])
    assert SECRET_TXT in record["inline_text"]
    assert record["mode"] == "inline"
    # SQLite persistence survives a new store instance.
    reopened = FileStore(db_path=app.state.file_store.db_path, uploads_dir=tmp_path / "uploads")
    assert reopened.get(body["file_id"])["filename"] == "notes.txt"


def test_repeated_upload_uses_hash_cache(client, monkeypatch):
    calls = []

    def fake_ocr(image):
        calls.append(1)
        return f"cached text {SECRET_IMG}"

    monkeypatch.setattr("app.files.images._ocr_image", fake_ocr)
    content = _image_bytes("PNG", "png")
    first = _upload(client, "same.png", content, "image/png")
    second = _upload(client, "same.png", content, "image/png")
    assert first.status_code == 200 and second.status_code == 200
    assert first.json()["file_id"] == second.json()["file_id"]
    assert len(calls) == 1


def test_txt_utf8_fallback(client):
    raw = "café secret".encode("cp1252")
    response = _upload(client, "latin.txt", raw, "text/plain")
    assert response.status_code == 200
    assert "café" in response.json()["preview"]


def test_docx_extracts_paragraphs_and_tables(client):
    content = _docx_bytes(
        ["Intro paragraph", f"Secret in paragraph: {SECRET_DOCX}"],
        [["Header A", "Header B"], ["table-cell", "TABLE-SECRET-9911"]],
    )
    response = _upload(client, "doc.docx", content)
    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "docx"
    record = app.state.file_store.get(body["file_id"])
    assert SECRET_DOCX in record["inline_text"]
    assert "TABLE-SECRET-9911" in record["inline_text"]
    assert "|" in record["inline_text"]


def test_pdf_text_layer_extracted(client):
    response = _upload(client, "paper.pdf", _pdf_bytes(SECRET_PDF), "application/pdf")
    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "pdf"
    assert body["method"] == "pdf"
    record = app.state.file_store.get(body["file_id"])
    assert SECRET_PDF in record["inline_text"]


def test_scanned_pdf_uses_render_and_ocr(client, monkeypatch):
    rendered = Image.new("RGB", (8, 8))

    class RenderedPage:
        def render(self, **kwargs):
            return SimpleNamespace(to_pil=lambda: rendered)

    class Document:
        def __init__(self, content):
            self.content = content

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def __getitem__(self, index):
            return RenderedPage()

    monkeypatch.setitem(sys.modules, "pypdfium2", SimpleNamespace(PdfDocument=Document))
    monkeypatch.setitem(
        sys.modules,
        "pytesseract",
        SimpleNamespace(image_to_string=lambda image, timeout: f"scanned {SECRET_PDF}"),
    )
    response = _upload(client, "scan.pdf", _blank_pdf_bytes(), "application/pdf")
    assert response.status_code == 200
    body = response.json()
    assert body["method"] == "pdf+ocr"
    assert "text only" in body["warning"].lower()
    assert SECRET_PDF in app.state.file_store.get(body["file_id"])["inline_text"]


def test_scanned_pdf_without_ocr_is_clear_error(client):
    response = _upload(client, "scan.pdf", _blank_pdf_bytes(), "application/pdf")
    assert response.status_code == 422
    message = response.json()["error"]["message"].lower()
    assert "ocr" in message or "no text" in message


def test_png_uses_ocr_fallback_and_marks_text_only(client, monkeypatch):
    # _ocr_image runs in a thread; asyncio.to_thread accepts a regular function.
    monkeypatch.setattr("app.files.images._ocr_image", lambda image: f"image text {SECRET_IMG}")
    response = _upload(client, "shot.png", _image_bytes("PNG", "png"), "image/png")
    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "image"
    assert body["method"] == "ocr"
    assert "text only" in body["warning"].lower()
    assert SECRET_IMG in body["preview"]


def test_jpg_uses_ocr_fallback(client, monkeypatch):
    monkeypatch.setattr("app.files.images._ocr_image", lambda image: f"jpeg text {SECRET_IMG}")
    response = _upload(client, "photo.jpg", _image_bytes("JPEG", "jpg"), "image/jpeg")
    assert response.status_code == 200
    assert response.json()["method"] == "ocr"
    assert SECRET_IMG in response.json()["preview"]


def test_vision_model_used_when_ram_is_enough(client, tmp_path, monkeypatch):
    model_dir = tmp_path / "vision_model"
    model_dir.mkdir()
    monkeypatch.setattr("app.files.images.find_vision_model", lambda: model_dir)
    monkeypatch.setattr("app.files.images.vision_memory_gb", lambda path: 1.0)
    monkeypatch.setattr(
        "app.files.images.psutil.virtual_memory",
        lambda: SimpleNamespace(available=8 * 1024 ** 3),
    )

    async def fake_vision(app_arg, model_path, image):
        return "vision description SECRET-VISION-7"

    monkeypatch.setattr("app.files.images.analyze_with_vision", fake_vision)
    response = _upload(client, "scene.png", _image_bytes("PNG", "png"), "image/png")
    assert response.status_code == 200
    body = response.json()
    assert body["method"] == "vision"
    assert body["warning"] is None
    assert "SECRET-VISION-7" in body["preview"]


def test_low_ram_for_vision_falls_back_to_ocr_text_only(client, tmp_path, monkeypatch):
    model_dir = tmp_path / "vision_model"
    model_dir.mkdir()
    monkeypatch.setattr("app.files.images.find_vision_model", lambda: model_dir)
    monkeypatch.setattr("app.files.images.vision_memory_gb", lambda path: 12.0)
    monkeypatch.setattr(
        "app.files.images.psutil.virtual_memory",
        lambda: SimpleNamespace(available=2 * 1024 ** 3),
    )
    monkeypatch.setattr("app.files.images._ocr_image", lambda image: f"ocr {SECRET_IMG}")
    response = _upload(client, "scene.png", _image_bytes("PNG", "png"), "image/png")
    assert response.status_code == 200
    assert response.json()["method"] == "ocr"
    assert "text only" in response.json()["warning"].lower()


def test_photo_with_no_text_returns_clear_error(client, monkeypatch):
    monkeypatch.setattr("app.files.images._ocr_image", lambda image: "")
    response = _upload(client, "blank.jpg", _image_bytes("JPEG", "jpg"), "image/jpeg")
    assert response.status_code == 422
    message = response.json()["error"]["message"].lower()
    assert "no text" in message
    assert "blank.jpg" in message


def test_corrupt_and_oversize_and_unsupported_files(client):
    bad_pdf = _upload(client, "bad.pdf", b"not a pdf", "application/pdf")
    assert bad_pdf.status_code == 400
    assert "signature" in bad_pdf.json()["error"]["message"].lower()

    corrupt_pdf = _upload(client, "corrupt.pdf", b"%PDF-garbage", "application/pdf")
    assert corrupt_pdf.status_code == 422
    assert "parse pdf" in corrupt_pdf.json()["error"]["message"].lower()

    bad_docx = _upload(client, "bad.docx", b"PK\x03\x04garbage", "application/octet-stream")
    assert bad_docx.status_code == 400
    assert "docx" in bad_docx.json()["error"]["message"].lower()

    bad_png = _upload(client, "bad.png", b"\x89PNG\r\n\x1a\n" + b"garbage", "image/png")
    assert bad_png.status_code == 400

    bad_jpg = _upload(client, "bad.jpg", b"garbage", "image/jpeg")
    assert bad_jpg.status_code == 400

    unsupported = _upload(client, "tool.exe", b"MZ\x90\x00", "application/octet-stream")
    assert unsupported.status_code == 400
    assert "unsupported file type" in unsupported.json()["error"]["message"].lower()

    huge = b"x" * (20 * 1024 * 1024 + 1)
    oversize = _upload(client, "huge.txt", huge, "text/plain")
    assert oversize.status_code == 413
    assert "20mb" in oversize.json()["error"]["message"].lower()


def test_empty_and_safe_filename(client, tmp_path):
    empty = _upload(client, "empty.txt", b"", "text/plain")
    assert empty.status_code == 422
    assert "no text could be extracted" in empty.json()["error"]["message"].lower()

    traversal = _upload(client, "../../evil name<T>.txt", b"safe content", "text/plain")
    assert traversal.status_code == 200
    body = traversal.json()
    assert body["filename"] == "evil name_T_.txt"
    assert "/" not in body["filename"] and "\\" not in body["filename"]
    record = app.state.file_store.get(body["file_id"])
    uploads_root = (tmp_path / "uploads").resolve()
    stored_path = __import__("pathlib").Path(record["path"]).resolve()
    assert uploads_root in stored_path.parents
    assert stored_path.name == "evil name_T_.txt"


def test_large_file_uses_rag_pipeline_or_fails_clearly(client):
    large_text = ("A" * 8001) + " LARGE-SECRET-555"
    no_store = _upload(client, "big.txt", large_text.encode(), "text/plain")
    assert no_store.status_code == 503
    assert "rag" in no_store.json()["error"]["message"].lower()

    class FakeVectorStore:
        def __init__(self):
            self.calls = []

        def ingest_text(self, text, filename, metadata=None):
            self.calls.append((len(text), filename, metadata))
            return "rag-doc-1"

    fake = FakeVectorStore()
    app.state.vector_store = fake
    response = _upload(client, "big.txt", large_text.encode(), "text/plain")
    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "rag"
    assert fake.calls and fake.calls[0][0] == len(large_text)
    record = app.state.file_store.get(body["file_id"])
    assert record["inline_text"] is None
    assert record["rag_document_id"] == "rag-doc-1"
    app.state.vector_store = None


class _FakeEngine:
    mode = None

    def __init__(self):
        self.calls = []
        self.tokenizer = None

    async def generate(self, input_data, **kwargs):
        self.calls.append((input_data, kwargs))
        return {"output": "ok", "finish_reason": "stop"}

    async def generate_stream(self, input_data, **kwargs):
        self.calls.append((input_data, kwargs))
        yield {"token": "ok", "finish_reason": None}
        yield {"token": "", "finish_reason": "stop"}


def test_chat_injects_file_text_before_chat_template(client):
    upload = _upload(client, "secret.txt", f"The code is {SECRET_TXT}".encode(), "text/plain")
    assert upload.status_code == 200
    file_id = upload.json()["file_id"]

    captured = {}

    def apply_chat_template(messages, **kwargs):
        captured["messages"] = messages
        return "RENDERED PROMPT"

    engine = _FakeEngine()
    engine.tokenizer = SimpleNamespace(apply_chat_template=apply_chat_template)
    app.state.active_engine = engine
    app.state.active_model = "fake-model"

    response = client.post("/v1/chat/completions", json={
        "messages": [{"role": "user", "content": "Repeat the secret code."}],
        "file_ids": [file_id],
        "stream": False,
    })
    assert response.status_code == 200
    user_message = [m for m in captured["messages"] if m["role"] == "user"][0]
    assert SECRET_TXT in user_message["content"]
    assert "Document: secret.txt" in user_message["content"]
    assert "Question: Repeat the secret code." in user_message["content"]
    system_message = [m for m in captured["messages"] if m["role"] == "system"][0]
    assert "Answer only from the document. If missing, say so." in system_message["content"]
    # The engine received the templated prompt rendered AFTER injection.
    assert engine.calls[0][0] == "RENDERED PROMPT"


def test_chat_unknown_file_id_is_404(client):
    engine = _FakeEngine()
    app.state.active_engine = engine
    response = client.post("/v1/chat/completions", json={
        "messages": [{"role": "user", "content": "hi"}],
        "file_ids": ["does-not-exist"],
    })
    assert response.status_code == 404
    assert "not found" in response.json()["error"]["message"].lower()
    assert engine.calls == []


def test_trim_history_never_drops_latest_user_file_text():
    messages = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "old " * 500},
        {"role": "assistant", "content": "reply " * 500},
        {"role": "user", "content": f"question\n\n[Attached file: a.txt]\n{SECRET_TXT}"},
    ]
    trimmed = _trim_history(messages, max_context_length=1)
    assert any(SECRET_TXT in m["content"] for m in trimmed)


def test_large_indexed_file_triggers_rag_retrieval(client):
    class FakeVectorStore:
        def __init__(self):
            self.context_calls = []

        def ingest_text(self, text, filename, metadata=None):
            return "rag-doc-2"

        def list_documents(self):
            return [{"id": "rag-doc-2", "filename": "big.txt", "chunks": 1}]

        def build_context(self, query_text, top_k=5, max_tokens=2048, score_threshold=0.0):
            self.context_calls.append(query_text)
            return SimpleNamespace(
                context_text="[Source: big.txt#0] LARGE-RAG-SECRET",
                results=[SimpleNamespace(
                    document_id="rag-doc-2",
                    content="[Source: big.txt#0] LARGE-RAG-SECRET",
                    metadata={"filename": "big.txt"},
                    score=0.9,
                )],
            )

    fake = FakeVectorStore()
    app.state.vector_store = fake
    response = _upload(client, "big.txt", (("B" * 8001) + " LARGE-RAG-SECRET").encode(), "text/plain")
    assert response.status_code == 200
    file_id = response.json()["file_id"]

    captured = {}

    def apply_chat_template(messages, **kwargs):
        captured["messages"] = messages
        return "RENDERED"

    engine = _FakeEngine()
    engine.tokenizer = SimpleNamespace(apply_chat_template=apply_chat_template)
    app.state.active_engine = engine
    app.state.active_model = "fake-model"
    chat = client.post("/v1/chat/completions", json={
        "messages": [{"role": "user", "content": "Which secret value is in the file?"}],
        "file_ids": [file_id],
        "use_rag": False,
        "stream": False,
    })
    assert chat.status_code == 200
    assert fake.context_calls == ["Which secret value is in the file?"]
    user_message = [m for m in captured["messages"] if m["role"] == "user"][0]
    assert "LARGE-RAG-SECRET" in user_message["content"]
    assert "Document: big.txt" in user_message["content"]
    assert "Question: Which secret value is in the file?" in user_message["content"]
    system = [m for m in captured["messages"] if m["role"] == "system"][0]
    assert "Answer only from the document. If missing, say so." in system["content"]
    app.state.vector_store = None


def test_vague_query_with_large_file_skips_retrieval_and_injects_document_head(client):
    class ChunkStore:
        def get_chunks_by_document(self, document_id):
            return [
                {"content": "[Page 1]\nFirst page text."},
                {"content": "[Page 2]\nThe secret code is VAGUE-SECRET-77."},
            ]

    class FakeVectorStore:
        def __init__(self):
            self.metadata_store = ChunkStore()
            self.context_calls = []

        def ingest_text(self, text, filename, metadata=None):
            return "rag-doc-vague"

        def build_context(self, **kwargs):
            self.context_calls.append(kwargs)
            raise AssertionError("retrieval must be skipped for vague queries")

    fake = FakeVectorStore()
    app.state.vector_store = fake
    upload = _upload(client, "notes.txt", (("C" * 9000) + " VAGUE-SECRET-77").encode(), "text/plain")
    assert upload.status_code == 200, upload.text
    file_id = upload.json()["file_id"]

    captured = {}

    def apply_chat_template(messages, **kwargs):
        captured["messages"] = messages
        return "RENDERED"

    engine = _FakeEngine()
    engine.tokenizer = SimpleNamespace(apply_chat_template=apply_chat_template)
    app.state.active_engine = engine
    app.state.active_model = "fake-model"

    response = client.post("/v1/chat/completions", json={
        "messages": [{"role": "user", "content": "summarize this pdf"}],
        "file_ids": [file_id],
        "use_rag": True,
        "stream": False,
    })
    assert response.status_code == 200
    assert fake.context_calls == []
    user = [m for m in captured["messages"] if m["role"] == "user"][0]["content"]
    assert "Document: notes.txt" in user
    assert "VAGUE-SECRET-77" in user
    assert "Question: summarize this pdf" in user
    app.state.vector_store = None


def test_large_file_truncates_with_visible_marker_and_reports_chars(client):
    app.state.vector_store = None
    # Inline small file stays under the char cap; force a tiny budget via settings.
    class FakeSettings:
        def get_general(self):
            return {"max_context_length": 400}
        def get_system_prompt(self):
            return "sys"

    old_settings = app.state.settings_service
    old_engine = app.state.active_engine
    old_model = app.state.active_model
    try:
        app.state.settings_service = FakeSettings()
        upload = _upload(client, "long.txt", ("word " * 1000).encode(), "text/plain")
        assert upload.status_code == 200
        captured = {}

        def apply_chat_template(messages, **kwargs):
            captured["messages"] = messages
            return "RENDERED"

        engine = _FakeEngine()
        engine.tokenizer = SimpleNamespace(apply_chat_template=apply_chat_template)
        app.state.active_engine = engine
        app.state.active_model = "fake-model"
        response = client.post("/v1/chat/completions", json={
            "messages": [{"role": "user", "content": "Find word."}],
            "file_ids": [upload.json()["file_id"]],
            "stream": False,
        })
        assert response.status_code == 200
        user = [m for m in captured["messages"] if m["role"] == "user"][0]["content"]
        assert "truncated: showing" in user
        assert "Question: Find word." in user
    finally:
        app.state.settings_service = old_settings
        app.state.active_engine = old_engine
        app.state.active_model = old_model


def test_vision_swap_unloads_previous_model_before_loading(monkeypatch, tmp_path):
    """analyze_with_vision unloads the active model first and restores it later."""
    events = []
    model_dir = tmp_path / "qwen-vision"
    model_dir.mkdir()

    class FakeActiveEngine:
        model_path = str(tmp_path / "active-text")

        async def unload(self):
            events.append("active.unload")

    class FakeVisionEngine:
        def __init__(self, model_path, hardware, memory_manager, task_metadata=None):
            self.task_metadata = task_metadata or {}

        async def load(self):
            events.append("vision.load")

        async def generate(self, input_data, **kwargs):
            events.append("vision.generate")
            return {"output": "secret from vision"}

        async def unload(self):
            events.append("vision.unload")

    class FakeManager:
        _load_lock = asyncio.Lock()

        async def load_model(self, model_id, mode="auto"):
            events.append(f"restore:{model_id}")
            return {}

    state = SimpleNamespace(
        active_engine=FakeActiveEngine(),
        active_model="active-text",
        active_mode="auto",
        model_manager=FakeManager(),
        hardware_profile={},
    )
    fake_app = SimpleNamespace(state=state)

    monkeypatch.setattr("app.core.task_resolver.TaskResolver.resolve", lambda path: {
        "task_type": "vision2seq", "input_modality": "multimodal",
        "multimodal_input": True, "is_generative": True, "supports_vision": True,
    })
    monkeypatch.setattr("app.engines.fullram.executor.FullRAMEngine", FakeVisionEngine)

    result = asyncio.run(analyze_with_vision(fake_app, model_dir, Image.new("RGB", (4, 4))))
    assert result == "secret from vision"
    assert events == [
        "active.unload",
        "vision.load",
        "vision.generate",
        "vision.unload",
        "restore:active-text",
    ]
