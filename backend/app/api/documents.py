"""HTTP API routes for document upload."""

from functools import lru_cache
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status

from app.core.config import Settings, get_settings
from app.core.rate_limiter import UploadRateLimiter
from app.core.security import DocumentError
from app.core.session import hash_session_token, require_session_token
from app.core.storage import DocumentStorage
from app.schemas.document import DocumentListItem, DocumentUploadResponse
from app.services.document_service import store_uploaded_pdf

router = APIRouter(prefix="/api/documents", tags=["documents"])


def _as_http_error(exc: DocumentError) -> HTTPException:
    return HTTPException(exc.status_code, detail={
        "error_code": exc.error_code, "message": exc.message,
    })


@lru_cache
def _cached_storage(upload_dir: str, database_path: str) -> DocumentStorage:
    return DocumentStorage(Path(upload_dir), Path(database_path))


@lru_cache
def _cached_rate_limiter(
    max_requests: int,
    window_seconds: int,
    max_keys: int,
) -> UploadRateLimiter:
    return UploadRateLimiter(
        max_requests=max_requests,
        window_seconds=window_seconds,
        max_keys=max_keys,
    )


def get_document_storage(settings: Settings = Depends(get_settings)) -> DocumentStorage:
    """Provide a process-wide DocumentStorage instance for the active settings."""
    return _cached_storage(str(settings.upload_dir), str(settings.database_path))


def get_upload_rate_limiter(settings: Settings = Depends(get_settings)) -> UploadRateLimiter:
    """Provide a process-wide UploadRateLimiter instance for the active settings."""
    return _cached_rate_limiter(
        settings.upload_rate_limit_requests,
        settings.upload_rate_limit_window_seconds,
        settings.rate_limit_max_keys,
    )


@router.post(
    "/upload",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    session_token: str = Depends(require_session_token),
    settings: Settings = Depends(get_settings),
    storage: DocumentStorage = Depends(get_document_storage),
    rate_limiter: UploadRateLimiter = Depends(get_upload_rate_limiter),
) -> DocumentUploadResponse:
    """Validate and securely store an uploaded digital PDF for the active session."""
    # Intentionally ignore X-Forwarded-For and other arbitrary proxy headers.
    client_ip = request.client.host if request.client else "unknown"
    allowed, retry_after = rate_limiter.check_and_record(
        session_key=hash_session_token(session_token),
        client_ip=client_ip,
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            headers={"Retry-After": str(retry_after)},
            detail={
                "error_code": "RATE_LIMIT_EXCEEDED",
                "message": "Too many upload requests. Please wait before trying again.",
            },
        )

    try:
        return await store_uploaded_pdf(
            upload=file,
            session_token=session_token,
            settings=settings,
            storage=storage,
        )
    except DocumentError as exc:
        raise _as_http_error(exc) from exc


@router.get("", response_model=list[DocumentListItem])
def list_documents(
    session_token: str = Depends(require_session_token),
    storage: DocumentStorage = Depends(get_document_storage),
) -> list[DocumentListItem]:
    """Return active documents for this session only."""
    result = []
    for row in storage.list_documents(session_token):
        result.append(DocumentListItem(
            document_id=row["document_id"], original_name=row["original_name"],
            file_size_bytes=row["file_size_bytes"], page_count=row["page_count"],
            indexed_pages=row["usable_pages"],
            skipped_pages=sorted(int(number) for number in (row["skipped_page_numbers"] or "").split(",") if number),
            status=row["status"], uploaded_at=row["created_at"], expires_at=row["expires_at"],
        ))
    return result


@router.delete("/{document_id}")
def delete_document(
    document_id: UUID,
    session_token: str = Depends(require_session_token),
    storage: DocumentStorage = Depends(get_document_storage),
) -> dict[str, object]:
    """Remove an owned, non-expired PDF and its extracted pages."""
    try:
        storage.delete_owned_document(str(document_id), session_token)
    except DocumentError as exc:
        raise _as_http_error(exc) from exc
    return {"deleted": True, "document_id": str(document_id)}
