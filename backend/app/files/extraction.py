"""Validate and extract text from chat attachments (.txt/.pdf/.docx)."""

import asyncio
import io
import zipfile
from pathlib import Path

from app.documents.extraction import decode_text


class FileValidationError(ValueError):
    """Bad extension, magic bytes, or malformed container."""


class ExtractionError(ValueError):
    """File was valid but no usable content could be extracted."""


class RagUnavailableError(RuntimeError):
    """Large file needs the existing RAG pipeline, which is unavailable."""


KIND_BY_SUFFIX = {
    ".txt": "text",
    ".pdf": "pdf",
    ".docx": "docx",
    ".png": "image",
    ".jpg": "image",
    ".jpeg": "image",
}

MIME_BY_SUFFIX = {
    ".txt": "text/plain",
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}

MAX_PDF_OCR_PAGES = 20


def validate_file(filename: str, content: bytes) -> tuple[str, str]:
    """Check extension and magic bytes. Returns (suffix, kind)."""
    suffix = Path(filename).suffix.lower()
    kind = KIND_BY_SUFFIX.get(suffix)
    if kind is None:
        raise FileValidationError(f"Unsupported file type: {suffix or '(no extension)'}")

    if not content:
        raise ExtractionError(f"No text could be extracted from '{filename}': the file is empty.")

    if kind == "text":
        if b"\x00" in content:
            raise FileValidationError("Text files must not contain NUL bytes")
    elif kind == "pdf":
        if not content.startswith(b"%PDF-"):
            raise FileValidationError("Invalid PDF signature")
    elif kind == "docx":
        if not content.startswith(b"PK\x03\x04"):
            raise FileValidationError("Invalid DOCX signature")
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                if "word/document.xml" not in archive.namelist():
                    raise FileValidationError("Invalid DOCX file: word/document.xml is missing")
                if sum(info.file_size for info in archive.infolist()) > 50 * 1024 * 1024:
                    raise FileValidationError("DOCX document data exceeds the 50MB limit")
        except zipfile.BadZipFile as exc:
            raise FileValidationError("Invalid DOCX file") from exc
    elif suffix == ".png":
        if not content.startswith(b"\x89PNG\r\n\x1a\n"):
            raise FileValidationError("Invalid PNG signature")
    elif suffix in (".jpg", ".jpeg"):
        if not content.startswith(b"\xff\xd8\xff"):
            raise FileValidationError("Invalid JPEG signature")
    return suffix, kind


def extract_plain_text(content: bytes) -> str:
    """UTF-8 (BOM tolerated) with cp1252/latin-1 fallback."""
    return decode_text(content)


def extract_docx_text(content: bytes) -> str:
    """Paragraphs and tables in document order via python-docx."""
    try:
        from docx import Document
        from docx.table import Table
        from docx.text.paragraph import Paragraph
    except ImportError as exc:  # pragma: no cover - dependency is in requirements
        raise ExtractionError("DOCX extraction needs python-docx. Install python-docx and retry.") from exc

    try:
        document = Document(io.BytesIO(content))
    except Exception as exc:
        raise ExtractionError(f"Could not parse DOCX file: {exc}") from exc

    parts: list[str] = []

    def add_table(table: Table) -> None:
        rows = []
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells]
            if any(cells):
                rows.append(" | ".join(cells))
        if rows:
            parts.append("\n".join(rows))

    if hasattr(document, "iter_inner_content"):
        for block in document.iter_inner_content():
            if isinstance(block, Paragraph):
                if block.text.strip():
                    parts.append(block.text)
            elif isinstance(block, Table):
                add_table(block)
    else:  # older python-docx: paragraphs then tables
        parts.extend(p.text for p in document.paragraphs if p.text.strip())
        for table in document.tables:
            add_table(table)
    return "\n\n".join(parts)


def _ocr_pdf_pages(content: bytes, page_indices: list[int]) -> list[str]:
    """Render scanned PDF pages with pypdfium2 and OCR them with pytesseract."""
    try:
        import pypdfium2
        import pytesseract
    except ImportError as exc:
        raise ExtractionError(
            "This PDF has no text layer and OCR is unavailable: install pypdfium2 and "
            "pytesseract, plus the Tesseract OCR executable."
        ) from exc
    from app.files.images import _configure_tesseract
    _configure_tesseract(pytesseract)

    pages: list[str] = []
    try:
        with pypdfium2.PdfDocument(content) as document:
            for index in page_indices[:MAX_PDF_OCR_PAGES]:
                bitmap = document[index].render(scale=1.5, rev_byteorder=True)
                image = bitmap.to_pil()
                if image.width * image.height > 20_000_000:
                    image.thumbnail((4000, 4000))
                text = (pytesseract.image_to_string(image, timeout=20) or "").strip()
                if text:
                    pages.append(f"[Page {index + 1}]\n{text}")
    except Exception as exc:
        message = str(exc)
        if exc.__class__.__name__ == "TesseractNotFoundError" or "tesseract is not installed" in message.lower():
            raise ExtractionError(
                "This PDF has no text layer and OCR is unavailable: the Tesseract OCR "
                "executable is not installed. Install Tesseract OCR and retry."
            ) from exc
        raise ExtractionError(f"Could not OCR scanned PDF pages: {message}") from exc
    return pages


def _extract_pdf_sync(content: bytes) -> tuple[str, list[int]]:
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(content))
    except Exception as exc:
        raise ExtractionError(f"Could not parse PDF file: {exc}") from exc
    if getattr(reader, "is_encrypted", False) and not reader.decrypt(""):
        raise ExtractionError("Password-protected PDFs are not supported")
    if len(reader.pages) > 1000:
        raise ExtractionError("PDFs with more than 1000 pages are not supported")

    parts: list[str] = []
    scanned: list[int] = []
    for number, page in enumerate(reader.pages, 1):
        try:
            page_text = (page.extract_text() or "").strip()
        except Exception as exc:
            raise ExtractionError(f"Could not read PDF page {number}: {exc}") from exc
        if page_text:
            parts.append(f"[Page {number}]\n{page_text}")
        else:
            scanned.append(number - 1)
    return "\n\n".join(parts), scanned


async def extract_pdf_text(content: bytes) -> dict:
    """pypdf text layer; pages without text are rendered + OCR'd."""
    text, scanned = await asyncio.to_thread(_extract_pdf_sync, content)
    method = "pdf"
    warning = None
    if scanned:
        try:
            ocr_parts = await asyncio.to_thread(_ocr_pdf_pages, content, scanned)
        except ExtractionError as exc:
            if text:
                return {"text": text, "method": method, "warning": f"Scanned pages were skipped: {exc}"}
            raise
        if ocr_parts:
            text = "\n\n".join(part for part in [text, *ocr_parts] if part)
            method = "pdf+ocr"
            warning = "Text only: scanned pages were read with OCR."
        elif text:
            warning = "Scanned pages had no readable text and were skipped."
        else:
            raise ExtractionError(
                "This PDF has no text layer and OCR found no text. Install the Tesseract "
                "OCR executable (pytesseract) or provide a PDF with a text layer."
            )
    return {"text": text, "method": method, "warning": warning}
