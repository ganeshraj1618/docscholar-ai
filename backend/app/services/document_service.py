"""Service handling bounded PDF upload streaming, validation, storage, and text extraction."""

import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import pymupdf
from fastapi import UploadFile

from app.core.config import Settings
from app.core.security import (
    UPLOAD_CHUNK_SIZE,
    DocumentError,
    has_pdf_extension,
    has_pdf_magic_bytes,
    sanitize_filename,
)
from app.core.storage import DocumentRecord, DocumentStorage
from app.schemas.document import DocumentUploadResponse
from app.services.extraction_service import extract_pdf_pages

logger = logging.getLogger(__name__)


def _remove_file_quietly(path: Path | None) -> None:
    if path is None:
        return
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.warning("Failed to remove temporary upload file.")


def _validate_pdf_structure(pdf_path: Path, max_pdf_pages: int) -> int:
    """Validate PDF readability, encryption status, and page count via PyMuPDF."""
    doc = None
    try:
        doc = pymupdf.open(str(pdf_path))
        if doc.needs_pass:
            raise DocumentError(
                status_code=422,
                error_code="ENCRYPTED_PDF_NOT_SUPPORTED",
                message="Password-protected PDFs are not supported. Please upload an unlocked PDF.",
            )

        page_count = len(doc)
        if page_count <= 0:
            raise DocumentError(
                status_code=400,
                error_code="INVALID_PDF",
                message="The uploaded PDF contains no readable pages.",
            )
        if page_count > max_pdf_pages:
            raise DocumentError(
                status_code=422,
                error_code="PDF_PAGE_LIMIT_EXCEEDED",
                message=f"PDF exceeds the maximum allowed limit of {max_pdf_pages} pages.",
            )
        return page_count
    except DocumentError:
        raise
    except (pymupdf.FileDataError, RuntimeError, ValueError) as exc:
        raise DocumentError(
            status_code=400,
            error_code="INVALID_PDF",
            message="The uploaded file is not a valid or readable PDF document.",
        ) from exc
    finally:
        if doc is not None:
            doc.close()


async def store_uploaded_pdf(
    *,
    upload: UploadFile,
    session_token: str,
    settings: Settings,
    storage: DocumentStorage,
) -> DocumentUploadResponse:
    """Stream, validate, persist, extract, and classify pages of a PDF upload."""
    if not has_pdf_extension(upload.filename):
        raise DocumentError(
            status_code=400,
            error_code="INVALID_FILE_EXTENSION",
            message="Only PDF (.pdf) files are accepted.",
        )

    safe_name = sanitize_filename(upload.filename)
    document_id = str(uuid4())
    storage.initialize()
    destination = storage.build_safe_storage_path(document_id)

    total_bytes = 0
    saved_to_disk = False
    registered_in_db = False
    rejected_for_no_text = False
    try:
        # Exclusive binary creation prevents accidental overwrites of existing files.
        with open(destination, "xb") as out_file:
            saved_to_disk = True
            while True:
                chunk = await upload.read(UPLOAD_CHUNK_SIZE)
                if not chunk:
                    break

                if total_bytes == 0 and not has_pdf_magic_bytes(chunk[:5]):
                    raise DocumentError(
                        status_code=400,
                        error_code="INVALID_PDF",
                        message="Invalid PDF signature: file header does not start with %PDF-.",
                    )

                total_bytes += len(chunk)
                if total_bytes > settings.max_file_size_bytes:
                    raise DocumentError(
                        status_code=413,
                        error_code="FILE_TOO_LARGE",
                        message=f"File exceeds the maximum allowed size of {settings.max_file_size_mb} MB.",
                    )

                out_file.write(chunk)

        if total_bytes == 0:
            raise DocumentError(
                status_code=400,
                error_code="EMPTY_FILE",
                message="The uploaded file is empty.",
            )

        page_count = _validate_pdf_structure(destination, settings.max_pdf_pages)

        now_utc = datetime.now(timezone.utc)
        expires_utc = now_utc + timedelta(hours=settings.session_ttl_hours)
        record = DocumentRecord(
            document_id=document_id,
            session_token=session_token,
            original_name=safe_name,
            storage_path=str(destination),
            file_size_bytes=total_bytes,
            page_count=page_count,
            status="uploaded",
            created_at=now_utc.isoformat(),
            expires_at=expires_utc.isoformat(),
        )

        inserted, quota_error = storage.register_document(
            record,
            max_documents_per_session=settings.max_documents_per_session,
            max_session_storage_bytes=settings.max_session_storage_bytes,
        )
        if not inserted:
            if quota_error == "SESSION_DOCUMENT_LIMIT_EXCEEDED":
                raise DocumentError(
                    status_code=409,
                    error_code=quota_error,
                    message=(
                        f"Session limit reached (maximum {settings.max_documents_per_session} "
                        "active PDFs)."
                    ),
                )
            raise DocumentError(
                status_code=409,
                error_code="SESSION_STORAGE_LIMIT_EXCEEDED",
                message=(
                    f"Aggregate session storage limit ({settings.max_session_storage_mb} MB) "
                    "exceeded."
                ),
            )
        registered_in_db = True

        # Transition lifecycle: uploaded -> extracting -> extracted (or rejected/failed).
        storage.update_document_status(document_id, session_token, "extracting")
        extracted_pages = extract_pdf_pages(
            destination,
            min_page_text_chars=settings.min_page_text_chars,
        )

        usable_pages = [page for page in extracted_pages if page.is_usable]
        skipped_pages = [page for page in extracted_pages if not page.is_usable]
        skipped_page_numbers = [page.page_number for page in skipped_pages]

        if not usable_pages:
            rejected_for_no_text = True
            raise DocumentError(
                status_code=422,
                error_code="NO_USABLE_TEXT",
                message=(
                    "This PDF contains insufficient extractable text across all pages. "
                    "Scanned or image-only PDFs are not supported yet because OCR is not "
                    "currently enabled."
                ),
            )

        storage.save_extracted_pages(
            document_id,
            session_token,
            [
                (
                    page.page_number,
                    page.extracted_text,
                    page.character_count,
                    page.is_usable,
                    page.skip_reason,
                )
                for page in extracted_pages
            ],
            new_status="extracted",
        )

        warning = None
        if skipped_page_numbers:
            joined = ", ".join(str(num) for num in skipped_page_numbers)
            warning = (
                f"Skipped {len(skipped_page_numbers)} page(s) with insufficient extractable "
                f"text: {joined}. OCR is not currently supported."
            )

        return DocumentUploadResponse(
            document_id=record.document_id,
            original_name=record.original_name,
            file_size_bytes=record.file_size_bytes,
            page_count=record.page_count,
            usable_pages=len(usable_pages),
            skipped_pages=len(skipped_pages),
            skipped_page_numbers=skipped_page_numbers,
            warning=warning,
            status="extracted",
            uploaded_at=record.created_at,
            expires_at=record.expires_at,
        )
    except DocumentError:
        if registered_in_db:
            try:
                if rejected_for_no_text:
                    storage.delete_document_and_pages(document_id, session_token)
                else:
                    storage.mark_extraction_failed(document_id, session_token)
            except Exception:
                logger.warning("Failed to update document state after rejection/failure.")
        if saved_to_disk:
            _remove_file_quietly(destination)
        raise
    except Exception as exc:
        if registered_in_db:
            try:
                storage.mark_extraction_failed(document_id, session_token)
            except Exception:
                logger.warning("Failed to mark document extraction failure state.")
        if saved_to_disk:
            _remove_file_quietly(destination)
        logger.exception("Unexpected error while storing or extracting uploaded PDF.")
        raise DocumentError(
            status_code=500,
            error_code="EXTRACTION_ERROR" if registered_in_db else "STORAGE_ERROR",
            message=(
                "Unable to extract text from the uploaded PDF document."
                if registered_in_db
                else "Unable to store the uploaded document right now."
            ),
        ) from exc
    finally:
        await upload.close()
