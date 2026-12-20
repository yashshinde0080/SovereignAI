"""File upload endpoint for chat attachments (/v1/files)."""

import logging

from fastapi import APIRouter, File, HTTPException, Request, UploadFile

from app.files.extraction import ExtractionError, FileValidationError, RagUnavailableError
from app.files.service import MAX_FILE_BYTES, process_upload

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("")
@router.post("/", include_in_schema=False)
async def upload_file(request: Request, file: UploadFile = File(...)):
    """Validate, extract, and store one chat attachment (max 20MB)."""
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > MAX_FILE_BYTES + 1024 * 1024:
                raise HTTPException(status_code=413, detail="File too large. Max: 20MB")
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid Content-Length")

    content = await file.read(MAX_FILE_BYTES + 1)
    if len(content) > MAX_FILE_BYTES:
        raise HTTPException(status_code=413, detail="File too large. Max: 20MB")

    filename = file.filename or "file"
    try:
        return await process_upload(request.app, filename, content)
    except FileValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ExtractionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RagUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("File upload failed for %s", filename)
        raise HTTPException(status_code=500, detail=f"Upload failed: {exc}") from exc
