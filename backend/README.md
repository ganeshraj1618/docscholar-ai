# DocScholar AI — Backend (Phase 2)

FastAPI backend foundation for **DocScholar AI**, providing secure PDF upload, validation, temporary local storage, SQLite metadata persistence, page-level text extraction, and usability classification.

> **Current scope:** Local PDF ingestion and Gemini question answering over one selected document's extracted page text. OCR, chunking, retrieval indexes, embeddings, and backend LaTeX generation are not implemented.

---

## Tech Stack
* **Python:** `3.12.16` (managed locally with `uv`, isolated in `backend/.venv/`)
* **Framework:** FastAPI + Uvicorn + Pydantic / Pydantic Settings
* **PDF Engine:** PyMuPDF (`pymupdf==2.3`)
* **Multipart Upload:** `python-multipart`
* **Storage:** Local filesystem (`backend/uploads/`) + standard-library SQLite (`backend/data/docscholar.db`)
* **Testing:** `pytest` + `httpx` (`TestClient`)
* **AI:** Official `google-genai` Python SDK; the API key remains on the backend.

---

## Environment Setup & Running

```bash
# 1. Create Python 3.12 virtual environment (if not already present)
.tools/uv-bin/uv venv backend/.venv --python 3.12

# 2. Install pinned dependencies
.tools/uv-bin/uv pip install --python backend/.venv/bin/python -r backend/requirements.txt

# 3. Copy environment template (never commit .env), then set GEMINI_API_KEY in backend/.env
cp backend/.env.example backend/.env

# 4. Start the backend locally
PYTHONPATH=backend backend/.venv/bin/uvicorn app.main:app --reload --port 8000

# 5. Run the automated test suite
PYTHONPATH=backend backend/.venv/bin/pytest -v backend/tests
```

Interactive OpenAPI docs are available locally at `http://127.0.0.1:8000/docs`.

---

## Configuration Variables (`backend/.env.example`)

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `APP_ENV` | `development` | Environment label |
| `ALLOWED_ORIGINS` | `http://localhost:5173` | Comma-separated CORS origins (`*` rejected) |
| `MAX_FILE_SIZE_MB` | `10` | Maximum PDF file size |
| `MAX_PDF_PAGES` | `100` | Maximum pages per PDF |
| `MIN_PAGE_TEXT_CHARS` | `30` | Non-whitespace character threshold for usable pages |
| `MAX_DOCUMENTS_PER_SESSION` | `10` | Maximum active PDFs per session |
| `MAX_SESSION_STORAGE_MB` | `50` | Maximum active storage per session |
| `SESSION_TTL_HOURS` | `24` | Expiration TTL for uploaded documents |
| `UPLOAD_DIR` | `uploads` | Local temporary PDF directory (resolved under `backend/`) |
| `DATABASE_PATH` | `data/docscholar.db` | SQLite metadata database path |
| `UPLOAD_MULTIPART_OVERHEAD_BYTES` | `1048576` | Extra request-body allowance (1 MB) above PDF limit |
| `CLEANUP_INTERVAL_SECONDS` | `300` | Periodic expiration cleanup interval |
| `UPLOAD_RATE_LIMIT_REQUESTS` | `5` | Max uploads per rate-limit window |
| `UPLOAD_RATE_LIMIT_WINDOW_SECONDS` | `60` | Rate-limit sliding window (seconds) |
| `RATE_LIMIT_MAX_KEYS` | `10000` | Cap on in-memory rate-limiter buckets |
| `GEMINI_API_KEY` | *(placeholder)* | Backend-only secret required for Q&A; masked with `SecretStr` |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Configurable economical Flash-Lite model |
| `GEMINI_TIMEOUT_SECONDS` | `30` | Provider request timeout (max 120 seconds) |
| `QA_MAX_CONTEXT_CHARS` | `60000` | Maximum page-labelled document text sent per question (max configurable 100000) |
| `QA_RATE_LIMIT_REQUESTS` | `10` | Maximum Q&A requests per session and client IP per window |
| `QA_RATE_LIMIT_WINDOW_SECONDS` | `60` | Q&A rate-limit window |

---

## Endpoints

### `GET /health`
Public liveness check (no session header required):
```bash
curl http://127.0.0.1:8000/health
# {"status": "ok"}
```

### `POST /api/documents/upload`
Requires a valid UUID v4 `X-Session-Token` header:
```bash
curl -X POST http://127.0.0.1:8000/api/documents/upload \
  -H "X-Session-Token: $(python3 -c 'import uuid; print(uuid.uuid4())')" \
  -F "file=@sample.pdf"
```

**Success (`201 Created`):**
```json
{
  "document_id": "63c5f17b-2254-485c-9d7d-cf2ada1b7b28",
  "original_name": "sample.pdf",
  "file_size_bytes": 1294,
  "page_count": 2,
  "usable_pages": 2,
  "skipped_pages": 0,
  "skipped_page_numbers": [],
  "warning": null,
  "status": "extracted",
  "uploaded_at": "2026-12-18T19:29:36.477260+00:00",
  "expires_at": "2026-12-19T19:29:36.477260+00:00"
}
```

**Rejected (`422 Unprocessable Entity` — no usable text):**
```json
{
  "detail": {
    "error_code": "NO_USABLE_TEXT",
    "message": "This PDF contains insufficient extractable text across all pages. Scanned or image-only PDFs are not supported yet because OCR is not currently enabled."
  }
}
```

Other error codes: `401 INVALID_SESSION_TOKEN`, `400 INVALID_FILE_EXTENSION`, `400 EMPTY_FILE`, `400 INVALID_PDF`, `413 FILE_TOO_LARGE`, `413 REQUEST_BODY_TOO_LARGE`, `422 ENCRYPTED_PDF_NOT_SUPPORTED`, `422 PDF_PAGE_LIMIT_EXCEEDED`, `409 SESSION_DOCUMENT_LIMIT_EXCEEDED`, `409 SESSION_STORAGE_LIMIT_EXCEEDED`, `429 RATE_LIMIT_EXCEEDED` (with `Retry-After`), `500 STORAGE_ERROR` / `EXTRACTION_ERROR`.

### `GET /api/documents`
Requires `X-Session-Token`; returns an array of the session's unexpired documents. Each item has `document_id`, `original_name`, `file_size_bytes`, `page_count`, `indexed_pages`, `skipped_pages` (a list of page numbers), `status`, `uploaded_at`, and `expires_at`. It never returns extracted text, internal paths, or session hashes.

### `DELETE /api/documents/{document_id}`
Requires `X-Session-Token` and ownership. Deletes the document, its extracted pages, and its local PDF. Returns `{"deleted":true,"document_id":"..."}`. Unknown or foreign documents return `404 DOCUMENT_NOT_FOUND`; expired documents return `410 DOCUMENT_EXPIRED`.

### `POST /api/questions/ask`
Requires `X-Session-Token`. The JSON request is:

```json
{"document_id":"63c5f17b-2254-485c-9d7d-cf2ada1b7b28","question":"What is the main finding?","history":[{"question":"What is the topic?","answer":"The document discusses ..."}]}
```

`question` is 1–1000 nonblank characters. `history` is optional and limited to four turns, each with a 1–1000-character question and 1–2000-character answer. Success returns:

```json
{"document_id":"63c5f17b-2254-485c-9d7d-cf2ada1b7b28","answer":"The document says ...","model":"gemini-3.5-flash-lite"}
```

The backend reads only usable pages for the owned, non-expired PDF from SQLite and sends page-labelled text directly to Gemini. It rejects documents above the context limit rather than truncating them. No citations are generated or verified. The backend returns structured `detail.error_code` and `detail.message` errors: `401 INVALID_SESSION_TOKEN`, `404 DOCUMENT_NOT_FOUND`, `410 DOCUMENT_EXPIRED`, `409 NO_USABLE_TEXT`, `413 DOCUMENT_CONTEXT_TOO_LARGE`, `422` for invalid input, `429 RATE_LIMIT_EXCEEDED` or `GEMINI_RATE_LIMITED`, `503 GEMINI_NOT_CONFIGURED`, `502 GEMINI_AUTH_ERROR` / `GEMINI_MODEL_UNAVAILABLE` / `GEMINI_NETWORK_ERROR` / `GEMINI_PROVIDER_ERROR` / `GEMINI_EMPTY_RESPONSE`, and `504 GEMINI_TIMEOUT`.

To configure a real key, obtain one from Google AI Studio, copy `.env.example` to `backend/.env`, and replace the `GEMINI_API_KEY` placeholder there. Keep `backend/.env` private; never put the key in a `VITE_` variable or frontend file. Automated tests mock Gemini and make no provider calls. A live call requires a valid key and network access.

---

## Validation, Classification & Security
* **PDF validation:** Checks `.pdf` extension, actual `%PDF-` magic bytes (ignoring client MIME type), request-body limit (`UploadBodySizeLimitMiddleware` with and without `Content-Length`), bounded `64 KB` streaming up to `10 MB`, password-protection rejection, and `100`-page cap.
* **Page classification:** Extracts text per 1-based page (`page.get_text("text")`), normalizes line endings and removes `\x00`, counts non-whitespace chars against `MIN_PAGE_TEXT_CHARS=30`, and classifies skipped pages as `EMPTY_PAGE`, `IMAGE_ONLY_PAGE` (heuristic via `page.get_images(full=False)`), or `INSUFFICIENT_TEXT`.
* **Session isolation:** Raw UUID v4 tokens are validated on requests and stored in SQLite only as deterministic SHA-256 digests. Internal storage paths and tokens are never returned or logged.
* **Rate limiting & cleanup:** Bounded in-memory sliding-window limiter (`request.client.host`, ignoring `X-Forwarded-For`). FastAPI `lifespan` runs startup recovery for interrupted `extracting` rows plus startup and periodic cleanup of expired documents.

---

## SQLite Tables (`backend/data/docscholar.db`)
* **`documents`:** `document_id` (PK), `session_token` (SHA-256 digest, indexed), `original_name` (sanitized), `storage_path`, `file_size_bytes`, `page_count`, `status` (`uploaded` / `extracting` / `extracted` / `failed`), `created_at`, `expires_at`.
* **`document_pages`:** Composite PK `(document_id, page_number)`, FK `document_id` → `documents(document_id)` `ON DELETE CASCADE`, `extracted_text`, `character_count`, `is_usable`, `skip_reason`.

---

## Known Limitations & Deferred Features
* Single-worker in-memory rate limiting (not shared across multiple workers; NAT/campus users share IP buckets).
* Startup recovery assumes a single-worker MVP architecture.
* `page.get_images(full=False)` is a heuristic, not definitive scanned-PDF detection.
* `pymupdf==2.3` bundles ML layout packages (`onnxruntime`, `numpy`); switching to `pymupdf-lite==2.3` is deferred until Phase 8 deployment optimization.
* Deferred: OCR, chunking, retrieval, embeddings, backend LaTeX `.tex` export, and frontend integration.
