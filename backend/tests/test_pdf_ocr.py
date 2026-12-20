import sys
from types import SimpleNamespace

from PIL import Image

from app.plugins.builtin.pdf_ingestion import PDFIngestionPlugin


def test_optional_ocr_extracts_only_requested_scanned_pages(monkeypatch):
    class RenderedPage:
        def render(self, **kwargs):
            return SimpleNamespace(to_pil=lambda: Image.new("RGB", (4, 4)))

    class Document:
        def __init__(self, content):
            self.content = content

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def __getitem__(self, index):
            return RenderedPage()

    outputs = iter(("Page two", "Page four"))
    monkeypatch.setitem(sys.modules, "pypdfium2", SimpleNamespace(PdfDocument=Document))
    monkeypatch.setitem(
        sys.modules,
        "pytesseract",
        SimpleNamespace(image_to_string=lambda image, timeout: next(outputs)),
    )

    assert PDFIngestionPlugin._ocr(b"pdf", [1, 3]) == [
        "[Page 2]\nPage two",
        "[Page 4]\nPage four",
    ]
