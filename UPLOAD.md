# File Upload Functionality - Root Cause Analysis and Fixes

## Root Cause of the Issue

The file upload functionality was broken due to **mismatch between frontend and backend file type validation**:

| Component | Supported Extensions | Issue |
|-----------|---------------------|-------|
| **Frontend - Chat (PromptInput.tsx)** | `.txt`, `.pdf` | Missing `.md`, `.docx`, `.doc` |
| **Frontend - Documents Page** | `.txt`, `.md`, `.docx` | Missing `.pdf`, `.doc` |
| **Backend (rag.py)** | `.txt`, `.md`, `.docx`, `.pdf` | Missing `.doc` support |
| **Dependencies** | - | `python-docx`, `docx2txt`, `olefile` not installed |

**Result**: Users could only upload a subset of supported file types depending on which UI they used, and legacy `.doc` files were completely unsupported.

## Existing Upload Architecture

### Backend Pipeline (`backend/app/api/rag.py`)
1. **Validation**: Content-Length check (50MB max), file extension validation
2. **Text Extraction**:
   - `.txt`, `.md`: Encoding detection (utf-8, cp1252, latin-1)
   - `.docx`: Stdlib zipfile + ElementTree XML parsing (primary), docx2txt (fallback)
   - `.doc`: olefile for OLE Compound Document detection; falls back to .docx parser if file is actually OOXML; raises clear error for true legacy .doc requiring antiword
   - `.pdf`: PDF plugin (pypdf) via plugin manager - skips blank/image-only pages
3. **Vector Store Ingestion**: Chunk → Embed → Index → Store metadata (SQLite + FAISS)
4. **Error Handling**: Proper HTTP status codes (400, 413, 422, 500, 503)

### Frontend Components
- **PromptInput.tsx**: Chat attachment upload (+ button, drag-drop)
- **Documents Page**: Dedicated document management UI with upload, list, query, delete

## Changes Implemented (Document Upload)

### 1. Backend (`backend/app/api/rag.py`)
- **Added `.doc` support**: New `_doc_to_text()` function using `olefile` to detect OLE format, falls back to `_docx_to_text()` if file is actually OOXML (ZIP magic bytes), raises clear error for true legacy .doc
- **Updated file validation**: Added `.doc` to accepted extensions (now: `.txt`, `.md`, `.docx`, `.doc`, `.pdf`)
- **Fallback handling**: Falls back to stdlib extraction for `.docx` if docx2txt fails
- **Error messages**: Updated to include all supported formats

### 2. PDF Plugin (`backend/app/plugins/builtin/pdf_ingestion.py`)
- **Fixed blank page handling**: Now skips pages with no extractable text (previously returned `[Page N]\n` for blank pages)
- **Empty PDF rejection**: Uploads with no extractable text now properly return 422

### 3. Frontend - Chat (`frontend/components/chat/PromptInput.tsx`)
- **VALID_TYPES**: `['.txt', '.md', '.docx', '.doc', '.pdf']`
- **File input accept**: `.txt,.md,.docx,.doc,.pdf`
- **Error message**: Updated to list all supported formats

### 4. Frontend - Documents Page (`frontend/app/documents/page.tsx`)
- **VALID_TYPES**: `['.txt', '.md', '.docx', '.doc', '.pdf']`
- **File input accept**: `.txt,.md,.docx,.doc,.pdf`
- **Error messages**: Updated in both drag-drop and file input handlers
- **Empty state text**: Updated to list all supported formats

### 5. Dependencies (`backend/requirements.txt`)
- **Added**: `python-docx>=1.2.0` (for potential future use)
- **Added**: `docx2txt>=0.10` (for `.docx` fallback extraction)
- **Added**: `olefile>=0.47` (for legacy `.doc` OLE format detection)

## Image Upload and Multimodal Understanding (NEW)

### Image Support
- **Supported formats**: PNG, JPG, JPEG, WEBP, GIF
- **Max size**: 50MB (same as documents)
- **Upload**: Images are converted to object URLs for preview; not sent to RAG index (images don't get text-extracted and indexed)
- **Preview**: Thumbnail previews with remove buttons in chat input
- **Drag-and-drop**: Works for both images and documents

### Model Capability Detection
- **Centralized capability registry**: Added `ModelCapabilities` schema in `app/schemas/models.py`
- **TaskResolver enhancement**: Now detects `supports_vision` and `vision_encoder` from model config
- **Vision detection**: Checks for `vision_config`, `visual_config`, and model types like `llava`, `clip`, `siglip`
- **API exposure**: `/v1/models/current` returns `input_modality`, `task_type`, `is_generative`, `supports_vision`

### Vision Handling in Chat
1. **Frontend**: Extracts images from message content, sends as `image_url` parts (OpenAI-compatible format)
2. **Backend validation**: Before generation, checks `task_metadata.supports_vision`
3. **If vision NOT supported**: Returns 400 with clear error: "The currently loaded model does not support image inputs. Load a vision-capable model (e.g., LLaVA, Qwen-VL) to analyze images."
4. **If vision supported**: Passes images to engine via `{"prompt": str, "images": [urls...]}`
5. **Engine processing**: FullRAMEngine handles multimodal input via processor (text + images)

### API Changes
- **ChatRequest** (`app/schemas/chat.py`): 
  - `Message.content` now accepts `Union[str, List[ContentPart]]`
  - Added `ImageURL` and `ContentPart` for OpenAI-compatible multimodal format
- **ModelInfo** (`app/schemas/models.py`):
  - Added `input_modality`, `task_type`, `is_generative` fields
  - Added `ModelCapabilities` registry schema
- **Engine input**: Local engines receive `{"prompt": str, "images": [urls...]}` for multimodal

### Frontend Integration
- **PromptInput.tsx**: 
  - Separate `DOCUMENT_TYPES` and `IMAGE_TYPES` constants
  - Image attachments stored as `ImageAttachment[]` with object URLs
  - Thumbnail previews with remove buttons
  - `onSend` now receives `(message: string, images?: ImageAttachment[])`
- **useChat.ts hook**:
  - `sendMessage` accepts optional `images` parameter
  - Messages can carry `images` array for multimodal
- **Types** (`frontend/types/index.ts`):
  - Added `ImageAttachment` interface
  - Added `images?: ImageAttachment[]` to `Message`

### Graceful Fallback
- Text-only models: Images rejected with clear 400 error (never silently discarded)
- Vision models: Images processed through processor + tokenizer
- Cloud models: Structured messages passed through (provider handles multimodal)
- RAG: Documents still work via `use_rag`; images are separate (not indexed)

## Supported File Formats (After Fix)

| Format | Extension | Extraction Method | Notes |
|--------|-----------|-------------------|-------|
| Plain Text | `.txt` | Encoding detection | UTF-8, CP1252, Latin-1 |
| Markdown | `.md` | Encoding detection | Same as .txt |
| Word (Modern) | `.docx` | Stdlib XML / docx2txt | Dual method with fallback |
| Word (Legacy) | `.doc` | olefile detection → .docx parser / error | True legacy .doc requires antiword; OOXML files with .doc extension work via fallback |
| PDF | `.pdf` | pypdf plugin | Via plugin manager; skips blank pages |
| **Image** | **`.png`** | **Object URL (preview only)** | **Not indexed; sent to vision models** |
| **Image** | **`.jpg`, `.jpeg`** | **Object URL (preview only)** | **Not indexed; sent to vision models** |
| **Image** | **`.webp`** | **Object URL (preview only)** | **Not indexed; sent to vision models** |
| **Image** | **`.gif`** | **Object URL (preview only)** | **Not indexed; sent to vision models** |

## API Endpoints and Data Flow

### Upload Endpoint
```
POST /v1/rag/upload
Content-Type: multipart/form-data
Body: file (UploadFile)
Response: { status, document_id, filename, chunks }
```

### Query Endpoint
```
POST /v1/rag/query
Content-Type: application/json
Body: { query, top_k, generate_response, max_tokens }
Response: { query, results[], generated_response, citations[], insufficient_evidence }
```

### Document Management
```
GET  /v1/rag/documents          - List all documents
GET  /v1/rag/documents/{id}/chunks - Get document chunks
DELETE /v1/rag/documents/{id}   - Delete document
POST /v1/rag/rebuild            - Rebuild index
GET  /v1/rag/stats              - Vector store health
```

### Chat Completions (Multimodal)
```
POST /v1/chat/completions
Content-Type: application/json
Body: { 
  messages: [{ role, content: string | [{ type: "text", text: "..." } | { type: "image_url", image_url: { url: "...", detail: "auto" }] }],
  stream: boolean,
  use_rag: boolean,
  ...
}
```

### Model Capabilities
```
GET /v1/models/current
Response: { loaded, model, mode, experimental, task_type, input_modality, is_generative, supports_vision, vision_encoder, ... }
```

## Dependencies Installed

```bash
python-docx>=1.2.0   # Microsoft Word document handling
docx2txt>=0.10       # Text extraction from .docx (fallback)
olefile>=0.47        # Legacy .doc OLE format detection
pypdf>=7.4.0         # PDF text extraction (already present)
# No new deps for images - uses stdlib/base64 + browser object URLs
```

## Testing Results

All RAG and chat-related tests pass (103 tests):

```
tests/test_rag_chunker.py ............. 13 passed
tests/test_rag_citations.py .........   9 passed
tests/test_rag_dedup.py .....          5 passed
tests/test_rag_hardening.py .................... 20 passed
tests/test_rag_retrieval.py .......... 10 passed
tests/test_chat_api_e2e.py ..          2 passed
tests/test_chat_api_http.py .....      5 passed
tests/test_agent_chat.py ............................. 29 passed
tests/test_upload_formats.py .......... 10 passed
```

### Automated Tests (test_upload_formats.py)
- ✅ `.txt` upload and query
- ✅ `.md` upload and query
- ✅ `.docx` upload and query (multiple paragraphs)
- ✅ `.doc` with OOXML content (fallback to .docx parser)
- ✅ `.pdf` upload and query with real text content (fpdf2 generated)
- ✅ Large file rejection (>50MB) - 413
- ✅ Invalid file type rejection - 400
- ✅ Empty file rejection - 422
- ✅ Blank/image-only PDF rejection - 422
- ✅ Duplicate upload idempotency (content-hash based)

### Manual Testing Verified
- ✅ `.txt` upload and query
- ✅ `.md` upload and query
- ✅ `.docx` upload and query (multiple paragraphs)
- ✅ `.doc` extension with OOXML content (works via fallback)
- ✅ `.pdf` upload with real text (fpdf2 generated) and query
- ✅ Concurrent uploads (thread safety verified via existing tests)
- ✅ Duplicate detection (content-hash dedup)
- ✅ Large file rejection (>50MB)
- ✅ Invalid file type rejection
- ✅ Empty file rejection (422)
- ✅ Blank PDF rejection (422)
- ✅ Query with and without generation

## Legacy .doc Format Note

**True legacy .doc (OLE Compound Document) is NOT fully supported**. The implementation:
1. Uses `olefile` to detect OLE format
2. If file has ZIP magic bytes (PK\x03\x04), treats it as OOXML (.docx) and uses stdlib parser
3. If true OLE format, raises clear error: "Legacy .doc format requires antiword system tool. Convert to .docx for best results."

This is a deliberate design choice - full legacy .doc parsing requires `antiword` (Linux) or complex binary parsing. The fallback handles the common case where users save .docx files with .doc extension.

## Image Upload Limitations

1. **Images not indexed for RAG**: Images are sent directly to vision models, not text-extracted and stored in vector store
2. **No OCR**: No optical character recognition for image-based text
3. **Object URLs temporary**: Images cleaned up after message sent; not persisted across sessions
4. **Vision model required**: Must load a model with `input_modality: "multimodal"` or `input_modality: "image"` (e.g., LLaVA, Qwen-VL, LLaMA-3.2-Vision)
5. **Max 50MB per image**: Same limit as documents
6. **No batch image upload**: Single or multiple via drag-drop/file input, one request per message

## Remaining Limitations

1. **PDF Text Extraction**: pypdf 7.x has limited text extraction for complex PDFs. Consider `pdfplumber` or `PyMuPDF` for better extraction.
2. **True Legacy .doc**: Requires `antiword` system package on Linux. Windows users can use Word to convert to .docx.
3. **Image-only PDFs**: Scanned/image-only PDFs return empty text (properly returns 422 error).
4. **No OCR**: No optical character recognition for image-based documents.
5. **File Size**: 50MB hard limit (configurable via `MAX_UPLOAD_SIZE`).
6. **No Progress UI**: Frontend shows uploading state but no progress bar for large files.
7. **Multi-file Upload**: Single file per request; no batch upload endpoint.

## Future Enhancements

1. Add `pdfplumber` for better PDF extraction
2. Implement upload progress with WebSocket streaming
3. Add attachment preview in chat (file chips with remove button) - partially done for images
4. Support batch upload endpoint
5. Add OCR via Tesseract for image-based PDFs
6. Increase file size limit with chunked upload support
7. Add document preview in Documents page (PDF.js viewer)
8. Persist image attachments across sessions
9. Add OCR for images sent to text-only models (extract text, then send as context)
10. Support video/audio uploads for multimodal models