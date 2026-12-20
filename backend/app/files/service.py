"""Upload processing: validate, extract text, persist, inline or RAG."""

import asyncio
import hashlib
import re
import shutil
import uuid
from pathlib import Path

from app.files.extraction import (
    KIND_BY_SUFFIX,
    MIME_BY_SUFFIX,
    ExtractionError,
    FileValidationError,
    RagUnavailableError,
    extract_docx_text,
    extract_pdf_text,
    extract_plain_text,
    validate_file,
)
from app.files.images import extract_image_text
from app.files.store import FileStore

MAX_FILE_BYTES = 20 * 1024 * 1024
# Small documents are injected whole into the prompt; larger ones go to RAG.
INLINE_MAX_CHARS = 8000

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._ -]+")


def sanitize_filename(filename: str) -> str:
    """Keep only a safe basename (no path traversal, no weird characters)."""
    name = Path((filename or "").replace("\\", "/")).name.strip()
    name = name.replace("..", ".")
    name = _SAFE_NAME_RE.sub("_", name).strip(" .")
    if not name:
        return "file.txt"
    if len(name) > 120:
        suffix = Path(name).suffix[:10]
        name = name[: 120 - len(suffix)] + suffix
    return name


def _store_for(app) -> FileStore:
    store = getattr(getattr(app, "state", None), "file_store", None)
    if store is None:
        store = FileStore()
        if getattr(app, "state", None) is not None:
            app.state.file_store = store
    return store


async def process_upload(app, filename: str, content: bytes) -> dict:
    """Validate + extract one uploaded file. Returns the API response dict."""
    safe_name = sanitize_filename(filename)
    suffix, kind = validate_file(safe_name, content)
    content_hash = hashlib.sha256(content).hexdigest()
    store = _store_for(app)
    cached = store.find_by_hash(content_hash)
    if cached and cached.get("path") and Path(cached["path"]).exists():
        # Same bytes uploaded before: skip re-parsing/OCR entirely.
        return {
            "file_id": cached["file_id"],
            "filename": cached["filename"],
            "type": cached["kind"],
            "chars": cached["chars"],
            "preview": cached["preview"],
            "size": cached["size_bytes"],
            "mode": cached["mode"],
            "method": cached["method"],
            "warning": cached["warning"],
        }

    method = "text"
    warning = None
    if kind == "text":
        text = extract_plain_text(content)
    elif kind == "docx":
        text = await asyncio.to_thread(extract_docx_text, content)
        method = "docx"
    elif kind == "pdf":
        extracted = await extract_pdf_text(content)
        text = extracted["text"]
        method = extracted["method"]
        warning = extracted.get("warning")
    else:
        extracted = await extract_image_text(content, suffix, app, safe_name)
        text = extracted["text"]
        method = extracted["method"]
        warning = extracted.get("warning")

    if not text or not text.strip():
        raise ExtractionError(f"No text could be extracted from '{safe_name}'. The file is empty or has no readable text.")

    file_id = uuid.uuid4().hex
    file_dir = store.uploads_dir / file_id
    stored_path = file_dir / safe_name

    preview = " ".join(text.split())[:200]
    chars = len(text)
    mode = "inline"
    rag_document_id = None
    inline_text = text

    if chars > INLINE_MAX_CHARS:
        vector_store = getattr(getattr(app, "state", None), "vector_store", None)
        if vector_store is None:
            raise RagUnavailableError(
                f"'{safe_name}' is too large to inject directly ({chars} characters). "
                "It must be indexed for retrieval, but the RAG index is unavailable."
            )
        try:
            rag_document_id = await asyncio.to_thread(
                vector_store.ingest_text,
                text=text,
                filename=safe_name,
                metadata={"filename": safe_name, "file_id": file_id},
            )
        except Exception as exc:
            raise RagUnavailableError(f"Could not index large file '{safe_name}' for retrieval: {exc}") from exc
        mode = "rag"
        inline_text = None

    file_dir.mkdir(parents=True, exist_ok=True)
    stored_path.write_bytes(content)

    record = {
        "file_id": file_id,
        "filename": safe_name,
        "mime_type": MIME_BY_SUFFIX.get(suffix, "application/octet-stream"),
        "kind": kind,
        "size_bytes": len(content),
        "chars": chars,
        "preview": preview,
        "inline_text": inline_text,
        "rag_document_id": rag_document_id,
        "mode": mode,
        "method": method,
        "warning": warning,
        "path": str(stored_path),
        "content_hash": content_hash,
    }
    try:
        store.save(record)
    except Exception:
        shutil.rmtree(file_dir, ignore_errors=True)
        raise

    return {
        "file_id": file_id,
        "filename": safe_name,
        "type": kind,
        "chars": chars,
        "preview": preview,
        "size": len(content),
        "mode": mode,
        "method": method,
        "warning": warning,
    }
