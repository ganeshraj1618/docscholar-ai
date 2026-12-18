"""Automated tests for Step 2.6 page classification, migrations, and quota cleanup."""

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.api.documents import get_document_storage, get_upload_rate_limiter
from app.core.config import Settings, get_settings
from app.core.rate_limiter import UploadRateLimiter
from app.core.security import DocumentError
from app.core.session import SESSION_HEADER_NAME
from app.core.storage import DocumentStorage
from app.main import create_app
from app.services.extraction_service import (
    SKIP_REASON_EMPTY_PAGE,
    SKIP_REASON_IMAGE_ONLY_PAGE,
    SKIP_REASON_INSUFFICIENT_TEXT,
    classify_page_text,
)


def _create_isolated_client(
    tmp_path: Path, **setting_overrides: object
) -> tuple[TestClient, Settings, DocumentStorage]:
    upload_dir = tmp_path / "uploads"
    db_path = tmp_path / "data" / "docscholar.db"
    settings = Settings(
        _env_file=None,
        upload_dir=upload_dir,
        database_path=db_path,
        **setting_overrides,
    )
    storage = DocumentStorage(upload_dir, db_path)
    limiter = UploadRateLimiter(max_requests=100, window_seconds=60, max_keys=1000)
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_document_storage] = lambda: storage
    app.dependency_overrides[get_upload_rate_limiter] = lambda: limiter
    return TestClient(app), settings, storage


def _make_pdf(pages: list[str], *, image_pages: set[int] | None = None) -> bytes:
    doc = pymupdf.open()
    try:
        for idx, text in enumerate(pages, start=1):
            page = doc.new_page()
            if text:
                page.insert_text((72, 72), text)
            if image_pages and idx in image_pages:
                pixmap = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 20, 20), 0)
                pixmap.set_rect(pixmap.irect, (120, 160, 210))
                page.insert_image(pymupdf.Rect(72, 140, 152, 220), pixmap=pixmap)
        return doc.tobytes()
    finally:
        doc.close()


def test_threshold_boundary_29_vs_30_non_whitespace_chars() -> None:
    text_29 = "a" * 29 + "   \n\t"
    text_30 = "a" * 30 + "   \n\t"

    assert classify_page_text(text_29, has_images=False, min_chars=30) == (
        29,
        False,
        SKIP_REASON_INSUFFICIENT_TEXT,
    )
    assert classify_page_text(text_30, has_images=False, min_chars=30) == (
        30,
        True,
        None,
    )


def test_whitespace_blank_image_only_and_mixed_classification() -> None:
    assert classify_page_text("   \n\t  ", has_images=False, min_chars=30) == (
        0,
        False,
        SKIP_REASON_EMPTY_PAGE,
    )
    assert classify_page_text("", has_images=False, min_chars=30) == (
        0,
        False,
        SKIP_REASON_EMPTY_PAGE,
    )
    assert classify_page_text("", has_images=True, min_chars=30) == (
        0,
        False,
        SKIP_REASON_IMAGE_ONLY_PAGE,
    )
    assert classify_page_text("a" * 35, has_images=True, min_chars=30) == (
        35,
        True,
        None,
    )


def test_partially_usable_pdf_accepted_with_accurate_metadata(tmp_path: Path) -> None:
    client, _settings, storage = _create_isolated_client(tmp_path)
    token = str(uuid4())
    pdf_bytes = _make_pdf(
        [
            "",
            "This page definitely contains more than thirty non whitespace characters.",
            "",
            "Short text",
            "Mixed image and text page with more than thirty non whitespace characters.",
        ],
        image_pages={3, 5},
    )

    res = client.post(
        "/api/documents/upload",
        headers={SESSION_HEADER_NAME: token},
        files={"file": ("partial.pdf", pdf_bytes, "application/pdf")},
    )

    assert res.status_code == 201
    body = res.json()
    assert body["page_count"] == 5
    assert body["usable_pages"] == 2
    assert body["skipped_pages"] == 3
    assert body["skipped_page_numbers"] == [1, 3, 4]
    assert body["warning"] is not None
    assert "1, 3, 4" in body["warning"]
    assert "indexed_pages" not in body

    pages = storage.get_document_pages(body["document_id"], token)
    assert [p.page_number for p in pages] == [1, 2, 3, 4, 5]
    assert (pages[0].is_usable, pages[0].skip_reason) == (False, SKIP_REASON_EMPTY_PAGE)
    assert (pages[1].is_usable, pages[1].skip_reason) == (True, None)
    assert (pages[2].is_usable, pages[2].skip_reason) == (False, SKIP_REASON_IMAGE_ONLY_PAGE)
    assert (pages[3].is_usable, pages[3].skip_reason) == (False, SKIP_REASON_INSUFFICIENT_TEXT)
    assert (pages[4].is_usable, pages[4].skip_reason) == (True, None)


def test_fully_unusable_pdf_rejected_and_cleaned_up(tmp_path: Path) -> None:
    client, _settings, storage = _create_isolated_client(tmp_path)
    token = str(uuid4())
    unusable_pdf = _make_pdf(["", "Short"], image_pages={1})

    res = client.post(
        "/api/documents/upload",
        headers={SESSION_HEADER_NAME: token},
        files={"file": ("scanned_like.pdf", unusable_pdf, "application/pdf")},
    )

    assert res.status_code == 422
    detail = res.json()["detail"]
    assert detail["error_code"] == "NO_USABLE_TEXT"
    assert "OCR" in detail["message"]
    assert list(storage.upload_dir.glob("*.pdf")) == []

    conn = sqlite3.connect(storage.database_path)
    try:
        doc_count = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
        page_count = conn.execute("SELECT COUNT(*) FROM document_pages").fetchone()[0]
    finally:
        conn.close()
    assert doc_count == 0
    assert page_count == 0


def test_database_migration_from_step_2_5_schema_is_idempotent(tmp_path: Path) -> None:
    db_path = tmp_path / "data" / "docscholar.db"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)

    # Create legacy Step 2.5 schema without Step 2.6 classification columns.
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            """
            CREATE TABLE documents (
                document_id TEXT PRIMARY KEY,
                session_token TEXT NOT NULL,
                original_name TEXT NOT NULL,
                storage_path TEXT NOT NULL,
                file_size_bytes INTEGER NOT NULL,
                page_count INTEGER NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE document_pages (
                document_id TEXT NOT NULL,
                page_number INTEGER NOT NULL,
                extracted_text TEXT NOT NULL,
                PRIMARY KEY (document_id, page_number),
                FOREIGN KEY (document_id) REFERENCES documents (document_id) ON DELETE CASCADE
            )
            """
        )
        conn.execute(
            "INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "legacy-doc",
                "legacy-session",
                "legacy.pdf",
                "/tmp/legacy.pdf",
                123,
                1,
                "extracted",
                now.isoformat(),
                (now + timedelta(hours=24)).isoformat(),
            ),
        )
        conn.execute(
            "INSERT INTO document_pages VALUES (?, ?, ?)",
            ("legacy-doc", 1, "Legacy extracted text."),
        )
        conn.commit()
    finally:
        conn.close()

    # Initialize twice via fresh instances to prove idempotency.
    DocumentStorage(tmp_path / "uploads", db_path).initialize()
    storage = DocumentStorage(tmp_path / "uploads", db_path)
    storage.initialize()

    pages = storage.get_document_pages("legacy-doc", "legacy-session")
    assert len(pages) == 1
    assert pages[0].extracted_text == "Legacy extracted text."
    assert pages[0].character_count == 0
    assert pages[0].is_usable is True
    assert pages[0].skip_reason is None


def test_failed_and_rejected_uploads_do_not_consume_session_quotas(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _settings, storage = _create_isolated_client(
        tmp_path, max_documents_per_session=1, max_session_storage_mb=1
    )
    token = str(uuid4())
    usable_pdf = _make_pdf(["Valid selectable text long enough to exceed the thirty char limit."])
    unusable_pdf = _make_pdf([""], image_pages={1})

    # 1. Rejected NO_USABLE_TEXT upload must not consume the 1-doc slot.
    rejected = client.post(
        "/api/documents/upload",
        headers={SESSION_HEADER_NAME: token},
        files={"file": ("unusable.pdf", unusable_pdf, "application/pdf")},
    )
    assert rejected.status_code == 422

    # 2. Failed EXTRACTION_ERROR upload must not consume the 1-doc slot.
    from app.services import document_service

    real_extract = document_service.extract_pdf_pages

    def _fail_once(*_args: object, **_kwargs: object) -> list[object]:
        raise DocumentError(
            status_code=500,
            error_code="EXTRACTION_ERROR",
            message="Simulated failure",
        )

    monkeypatch.setattr(document_service, "extract_pdf_pages", _fail_once)
    failed = client.post(
        "/api/documents/upload",
        headers={SESSION_HEADER_NAME: token},
        files={"file": ("boom.pdf", usable_pdf, "application/pdf")},
    )
    assert failed.status_code == 500

    # 3. Valid upload must still succeed using the untouched session slot.
    monkeypatch.setattr(document_service, "extract_pdf_pages", real_extract)
    ok = client.post(
        "/api/documents/upload",
        headers={SESSION_HEADER_NAME: token},
        files={"file": ("ok.pdf", usable_pdf, "application/pdf")},
    )
    assert ok.status_code == 201
    assert len(list(storage.upload_dir.glob("*.pdf"))) == 1
