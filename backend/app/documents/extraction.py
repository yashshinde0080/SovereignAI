"""Text extraction and format validation for uploaded documents."""

import io
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from xml.etree import ElementTree


DOCUMENT_TYPES = {
    ".txt": {"text/plain", "text/markdown", "application/octet-stream"},
    ".md": {"text/markdown", "text/plain", "application/octet-stream"},
    ".pdf": {"application/pdf", "application/octet-stream"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/octet-stream",
    },
    ".doc": {"application/msword", "application/octet-stream"},
}


def validate_document(filename: str, content_type: str, content: bytes) -> str:
    """Validate extension, declared MIME type, and the format signature."""
    suffix = Path(filename).suffix.lower()
    allowed_mimes = DOCUMENT_TYPES.get(suffix)
    if allowed_mimes is None:
        raise ValueError(f"Unsupported file type: {suffix or '(no extension)'}")
    if content_type and content_type.lower().split(";", 1)[0] not in allowed_mimes:
        raise ValueError(f"Content type does not match {suffix} files")
    if suffix == ".pdf" and not content.startswith(b"%PDF-"):
        raise ValueError("Invalid PDF signature")
    if suffix == ".docx":
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                total_size = sum(info.file_size for info in archive.infolist())
                info = archive.getinfo("word/document.xml")
                if total_size > 50 * 1024 * 1024 or info.file_size > 50 * 1024 * 1024:
                    raise ValueError("DOCX document data exceeds the 50MB limit")
                if any(
                    item.file_size > 1024 * 1024
                    and item.file_size / max(item.compress_size, 1) > 100
                    for item in archive.infolist()
                ):
                    raise ValueError("DOCX contains an unsafe compression ratio")
        except (zipfile.BadZipFile, KeyError) as exc:
            raise ValueError("Invalid DOCX file") from exc
    if suffix == ".doc" and not content.startswith(bytes.fromhex("D0CF11E0A1B11AE1")):
        raise ValueError("Invalid legacy DOC signature")
    if suffix in (".txt", ".md") and b"\x00" in content:
        raise ValueError("Text files must not contain NUL bytes")
    return suffix


def decode_text(content: bytes) -> str:
    """Decode common text encodings; latin-1 is the non-failing last fallback."""
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    return content.decode("latin-1", errors="replace")


def docx_to_text(content: bytes) -> str:
    """Extract Word paragraphs from OOXML without a python-docx dependency."""
    namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            document = ElementTree.fromstring(archive.read("word/document.xml"))
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError) as exc:
        raise ValueError(f"Invalid DOCX file: {exc}") from exc
    return "\n\n".join(
        "".join(node.text or "" for node in paragraph.iter(f"{namespace}t"))
        for paragraph in document.iter(f"{namespace}p")
    )


def doc_to_text(content: bytes) -> str:
    """Extract legacy Word text with an installed antiword or LibreOffice."""
    executable = shutil.which("antiword")
    converter = "antiword" if executable else None
    if not executable:
        executable = shutil.which("soffice") or shutil.which("libreoffice")
        converter = "libreoffice" if executable else None
    if not executable:
        raise ValueError(
            "Legacy .doc extraction requires Antiword or LibreOffice. "
            "Install one of these optional tools, or convert the file to .docx."
        )

    with tempfile.TemporaryDirectory(prefix="sovereign-doc-") as directory:
        source = Path(directory) / "upload.doc"
        source.write_bytes(content)
        if converter == "antiword":
            result = subprocess.run(
                [executable, str(source)],
                capture_output=True,
                timeout=30,
                check=False,
            )
            if result.returncode:
                raise ValueError("Antiword could not extract this DOC file")
            return decode_text(result.stdout)

        result = subprocess.run(
            [executable, "--headless", "--convert-to", "txt:Text", "--outdir", directory, str(source)],
            capture_output=True,
            timeout=30,
            check=False,
        )
        output = Path(directory) / "upload.txt"
        if result.returncode or not output.is_file():
            raise ValueError("LibreOffice could not extract this DOC file")
        return decode_text(output.read_bytes())
