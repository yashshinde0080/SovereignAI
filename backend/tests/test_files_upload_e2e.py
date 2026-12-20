"""Offline end-to-end: upload each file type, real model repeats the secret.

Uses the installed workspace model Qwen-Qwen2.5-0.5B-Instruct via FullRAM and
real local OCR (Tesseract). Skips when the model is not installed.
"""

import asyncio
import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from app.engines.fullram.executor import FullRAMEngine
from app.files.store import FileStore
from app.main import app

MODEL_DIR = (
    Path(__file__).resolve().parents[2]
    / "workspace" / "models" / "installed" / "Qwen-Qwen2.5-0.5B-Instruct"
)


def _docx_bytes(paragraph: str, table_value: str) -> bytes:
    from docx import Document

    doc = Document()
    doc.add_paragraph("Attachment test document.")
    doc.add_paragraph(paragraph)
    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Code"
    table.cell(0, 1).text = table_value
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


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
    stream.set_data(f"BT /F1 14 Tf 72 720 Td ({text}) Tj ET".encode("latin-1"))
    page[NameObject("/Contents")] = writer._add_object(stream)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def _image_bytes(text: str | None, fmt: str = "PNG") -> bytes:
    image = Image.new("RGB", (900, 180), "white")
    if text:
        draw = ImageDraw.Draw(image)
        font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 48)
        draw.text((30, 55), text, fill="black", font=font)
    else:
        draw = ImageDraw.Draw(image)
        draw.rectangle((40, 40, 400, 140), fill="navy")
        draw.ellipse((500, 30, 800, 150), fill="orange")
    out = io.BytesIO()
    image.save(out, format=fmt)
    return out.getvalue()


def _scanned_pdf_bytes(text: str) -> bytes:
    """Image-only PDF (no text layer) produced from a PIL image."""
    image = Image.open(io.BytesIO(_image_bytes(text, "PNG"))).convert("RGB")
    out = io.BytesIO()
    image.save(out, format="PDF")
    return out.getvalue()


@pytest.fixture(scope="module")
def live_model(tmp_path_factory):
    if not MODEL_DIR.exists():
        pytest.skip(f"Model not installed: {MODEL_DIR}")
    tmp = tmp_path_factory.mktemp("files-e2e")
    app.state.file_store = FileStore(db_path=tmp / "files.db", uploads_dir=tmp / "uploads")
    app.state.vector_store = None
    app.state.settings_service = None

    engine = FullRAMEngine(str(MODEL_DIR), {}, None)
    asyncio.run(engine.load())
    app.state.active_engine = engine
    app.state.active_model = MODEL_DIR.name
    app.state.active_mode = "fullram"

    client = TestClient(app)
    yield client, engine
    app.state.active_engine = None
    app.state.active_model = None
    asyncio.run(engine.unload())


def _ask_for_secret(client, upload_response, secret: str) -> str:
    assert upload_response.status_code == 200, upload_response.text
    body = upload_response.json()
    assert secret in body["preview"], body
    response = client.post("/v1/chat/completions", json={
        "messages": [{
            "role": "user",
            "content": "Repeat the text in the attached file exactly, output nothing else.",
        }],
        "file_ids": [body["file_id"]],
        "stream": False,
        "max_tokens": 96,
        "temperature": 0.0,
    })
    assert response.status_code == 200, response.text
    return response.json()["choices"][0]["message"]["content"]


def test_txt_secret_repeated_by_model(live_model):
    client, _ = live_model
    secret = "ZEBRA-7419-KILO"
    upload = client.post("/v1/files", files={"file": ("secret.txt", f"The secret code is {secret}.".encode(), "text/plain")})
    answer = _ask_for_secret(client, upload, secret)
    assert secret in answer.upper(), answer


def test_docx_secret_repeated_by_model(live_model):
    client, _ = live_model
    secret = "MANGO-2851-TANGO"
    content = _docx_bytes(f"Paragraph secret: {secret}", secret)
    upload = client.post("/v1/files", files={"file": ("secret.docx", content, "application/octet-stream")})
    answer = _ask_for_secret(client, upload, secret)
    assert secret in answer.upper(), answer


def test_pdf_secret_repeated_by_model(live_model):
    client, _ = live_model
    secret = "OTTER-3690-LIMA"
    upload = client.post("/v1/files", files={"file": ("secret.pdf", _pdf_bytes(f"Secret: {secret}"), "application/pdf")})
    answer = _ask_for_secret(client, upload, secret)
    assert secret in answer.upper(), answer


def test_scanned_pdf_secret_repeated_by_model(live_model):
    client, _ = live_model
    secret = "BISON-6203-ECHO"
    upload = client.post("/v1/files", files={"file": ("scan.pdf", _scanned_pdf_bytes(secret), "application/pdf")})
    body = upload.json()
    assert upload.status_code == 200, upload.text
    assert body["method"] == "pdf+ocr"
    answer = _ask_for_secret(client, upload, secret)
    assert secret in answer.upper(), answer


def test_png_secret_repeated_by_model(live_model):
    client, _ = live_model
    secret = "TIGER-4402-NOVA"
    upload = client.post("/v1/files", files={"file": ("secret.png", _image_bytes(secret, "PNG"), "image/png")})
    answer = _ask_for_secret(client, upload, secret)
    assert secret in answer.upper(), answer


def test_jpg_secret_repeated_by_model(live_model):
    client, _ = live_model
    secret = "HERON-5108-VEGA"
    upload = client.post("/v1/files", files={"file": ("secret.jpg", _image_bytes(secret, "JPEG"), "image/jpeg")})
    answer = _ask_for_secret(client, upload, secret)
    assert secret in answer.upper(), answer


def test_photo_with_no_text_is_clear_error(live_model):
    client, _ = live_model
    upload = client.post("/v1/files", files={"file": ("photo.png", _image_bytes(None, "PNG"), "image/png")})
    assert upload.status_code == 422
    message = upload.json()["error"]["message"].lower()
    assert "no text" in message and "photo.png" in message
