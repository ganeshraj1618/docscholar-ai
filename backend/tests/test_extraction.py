"""Automated tests for Step 2.5 PDF text extraction and page-level storage."""

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.api.documents import get_document_storage
from app.core.config import Settings, get_settings
from app.core.security import DocumentError
from app.core.session import SESSION_HEADER_NAME
from app.core.storage import DocumentRecord, DocumentStorage
from app.main import create_app
from app.services.extraction_service import extract_pdf_pages, normalize_extracted_text


def _create_isolated_client(
    tmp_path: Path,
) -> tuple[TestClient, Settings, DocumentStorage]:
    upload_dir = tmp_path / "uploads"
    db_path = tmp_path / "data" / "docscholar.db"
    settings = Settings(_env_file=None, upload_dir=upload_dir, database_path=db_path)
    storage = DocumentStorage(upload_dir, db_path)
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_document_storage] = lambda: storage
    return TestClient(app), settings, storage


def _make_pdf(pages: list[str], *, image_pages: set[int] | None = None) -> bytes:
    """Create a PDF from text strings; optional 1-based `image_pages` add an embedded image."""
    doc = pymupdf.open()
    try:
        for idx, text in enumerate(pages, start=1):
            page = doc.new_page()
            if text:
                page.insert_text((72, 72), text)
            if image_pages and idx in image_pages:
                pixmap = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 20, 20), 0)
                pixmap.set_rect(pixmap.irect, (200, 100, 50))
                page.insert_image(pymupdf.Rect(72, 140, 152, 220), pixmap=pixmap)
        return doc.tobytes()
    finally:
        doc.close()


def test_normalize_extracted_text_preserves_meaning() -> None:
    raw = "Line one\r\nLine two\rLine three\x00!\n\nParagraph two."
    assert normalize_extracted_text(raw) == "Line one\nLine two\nLine three!\n\nParagraph two."


def test_single_and_multipage_extraction_order_and_sqlite_storage(tmp_path: Path) -> None:
    client, _settings, storage = _create_isolated_client(tmp_path)
    token = str(uuid4())

    single_bytes = _make_pdf(["Only page content with enough selectable characters for testing."])
    single_res = client.post(
        "/api/documents/upload",
        headers={SESSION_HEADER_NAME: token},
        files={"file": ("single.pdf", single_bytes, "application/pdf")},
    )
    assert single_res.status_code == 201
    single_id = single_res.json()["document_id"]
    single_pages = storage.get_document_pages(single_id, token)
    assert [(p.page_number, "Only page content" in p.extracted_text) for p in single_pages] == [
        (1, True)
    ]

    multi_bytes = _make_pdf(
        [
            "Page one alpha with sufficient selectable text.\nSecond line on page one.",
            "Page two beta containing enough readable characters to pass threshold.",
            "Page three gamma containing enough readable characters to pass threshold.",
        ]
    )
    multi_res = client.post(
        "/api/documents/upload",
        headers={SESSION_HEADER_NAME: token},
        files={"file": ("multi.pdf", multi_bytes, "application/pdf")},
    )
    assert multi_res.status_code == 201
    multi_body = multi_res.json()
    assert multi_body["status"] == "extracted"
    assert "extracted_text" not in multi_body
    assert "Page one alpha." not in multi_res.text

    pages = storage.get_document_pages(multi_body["document_id"], token)
    assert [p.page_number for p in pages] == [1, 2, 3]
    assert "Page one alpha with sufficient selectable text." in pages[0].extracted_text
    assert "Second line on page one." in pages[0].extracted_text
    assert "Page two beta" in pages[1].extracted_text
    assert "Page three gamma" in pages[2].extracted_text


def test_unicode_text_preserved(tmp_path: Path) -> None:
    pdf_path = tmp_path / "unicode.pdf"
    sample = "Café naïve résumé © über Straße"
    pdf_path.write_bytes(_make_pdf([sample]))

    pages = extract_pdf_pages(pdf_path)

    assert len(pages) == 1
    assert pages[0].page_number == 1
    assert sample in pages[0].extracted_text


def test_empty_and_mixed_text_image_pages_preserved(tmp_path: Path) -> None:
    client, _settings, storage = _create_isolated_client(tmp_path)
    token = str(uuid4())
    pdf_bytes = _make_pdf(
        [
            "Intro text page with enough selectable characters to be classified usable.",
            "",
            "Text with diagram page containing enough selectable characters to be usable.",
        ],
        image_pages={2, 3},
    )

    res = client.post(
        "/api/documents/upload",
        headers={SESSION_HEADER_NAME: token},
        files={"file": ("mixed.pdf", pdf_bytes, "application/pdf")},
    )

    assert res.status_code == 201
    doc_id = res.json()["document_id"]
    pages = storage.get_document_pages(doc_id, token)
    assert [p.page_number for p in pages] == [1, 2, 3]
    assert pages[0].is_usable is True
    assert pages[1].is_usable is False
    assert pages[1].skip_reason == "IMAGE_ONLY_PAGE"
    assert pages[2].is_usable is True
    assert "Intro text page" in pages[0].extracted_text
    assert pages[1].extracted_text == ""
    assert "Text with diagram page" in pages[2].extracted_text


def test_duplicate_extraction_replaces_without_duplicates(tmp_path: Path) -> None:
    storage = DocumentStorage(tmp_path / "uploads", tmp_path / "data" / "docscholar.db")
    token = str(uuid4())
    doc_id = str(uuid4())
    now = datetime.now(timezone.utc)
    record = DocumentRecord(
        document_id=doc_id,
        session_token=token,
        original_name="dup.pdf",
        storage_path=str(tmp_path / "uploads" / f"{doc_id}.pdf"),
        file_size_bytes=100,
        page_count=2,
        status="uploaded",
        created_at=now.isoformat(),
        expires_at=(now + timedelta(hours=24)).isoformat(),
    )
    inserted, _ = storage.register_document(
        record, max_documents_per_session=10, max_session_storage_bytes=50 * 1024 * 1024
    )
    assert inserted is True

    storage.save_extracted_pages(doc_id, token, [(1, "First run p1"), (2, "First run p2")])
    storage.save_extracted_pages(doc_id, token, [(1, "Second run p1"), (2, "Second run p2")])

    pages = storage.get_document_pages(doc_id, token)
    assert len(pages) == 2
    assert [(p.page_number, p.extracted_text) for p in pages] == [
        (1, "Second run p1"),
        (2, "Second run p2"),
    ]


def test_foreign_key_prevents_orphaned_pages_and_cascades_delete(tmp_path: Path) -> None:
    storage = DocumentStorage(tmp_path / "uploads", tmp_path / "data" / "docscholar.db")
    storage.initialize()

    conn = sqlite3.connect(storage.database_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO document_pages (document_id, page_number, extracted_text) VALUES (?, ?, ?)",
                ("non-existent-doc", 1, "orphan"),
            )
    finally:
        conn.close()

    token = str(uuid4())
    doc_id = str(uuid4())
    now = datetime.now(timezone.utc)
    record = DocumentRecord(
        document_id=doc_id,
        session_token=token,
        original_name="cascade.pdf",
        storage_path=str(tmp_path / "uploads" / f"{doc_id}.pdf"),
        file_size_bytes=100,
        page_count=1,
        status="uploaded",
        created_at=now.isoformat(),
        expires_at=(now + timedelta(hours=24)).isoformat(),
    )
    storage.register_document(
        record, max_documents_per_session=10, max_session_storage_bytes=50 * 1024 * 1024
    )
    storage.save_extracted_pages(doc_id, token, [(1, "hello")])

    conn = sqlite3.connect(storage.database_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("DELETE FROM documents WHERE document_id = ?", (doc_id,))
        conn.commit()
        remaining = conn.execute(
            "SELECT COUNT(*) FROM document_pages WHERE document_id = ?", (doc_id,)
        ).fetchone()[0]
    finally:
        conn.close()
    assert remaining == 0


def test_extraction_failure_marks_failed_cleans_file_and_leaves_no_pages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _settings, storage = _create_isolated_client(tmp_path)
    token = str(uuid4())
    pdf_bytes = _make_pdf(["Page one text."])

    def _fail_extract(_path: Path) -> list[object]:
        raise DocumentError(
            status_code=500,
            error_code="EXTRACTION_ERROR",
            message="Unable to extract text from the uploaded PDF document.",
        )

    monkeypatch.setattr(
        "app.services.document_service.extract_pdf_pages",
        _fail_extract,
    )

    res = client.post(
        "/api/documents/upload",
        headers={SESSION_HEADER_NAME: token},
        files={"file": ("broken_extract.pdf", pdf_bytes, "application/pdf")},
    )

    assert res.status_code == 500
    assert res.json()["detail"]["error_code"] == "EXTRACTION_ERROR"
    assert str(storage.upload_dir) not in res.text
    assert list(storage.upload_dir.glob("*.pdf")) == []

    conn = sqlite3.connect(storage.database_path)
    try:
        status_row = conn.execute("SELECT status FROM documents").fetchone()
        page_count = conn.execute("SELECT COUNT(*) FROM document_pages").fetchone()[0]
    finally:
        conn.close()
    assert status_row is not None
    assert status_row[0] == "failed"
    assert page_count == 0


def test_session_isolation_and_expired_document_rejected(tmp_path: Path) -> None:
    storage = DocumentStorage(tmp_path / "uploads", tmp_path / "data" / "docscholar.db")
    owner = str(uuid4())
    stranger = str(uuid4())
    doc_id = str(uuid4())
    now = datetime.now(timezone.utc)

    record = DocumentRecord(
        document_id=doc_id,
        session_token=owner,
        original_name="private.pdf",
        storage_path=str(tmp_path / "uploads" / f"{doc_id}.pdf"),
        file_size_bytes=50,
        page_count=1,
        status="uploaded",
        created_at=(now - timedelta(hours=25)).isoformat(),
        expires_at=(now - timedelta(hours=1)).isoformat(),
    )
    storage.register_document(
        record, max_documents_per_session=10, max_session_storage_bytes=50 * 1024 * 1024
    )

    with pytest.raises(DocumentError) as wrong_session:
        storage.get_document_pages(doc_id, stranger)
    assert wrong_session.value.status_code == 404
    assert wrong_session.value.error_code == "DOCUMENT_NOT_FOUND"

    with pytest.raises(DocumentError) as expired_read:
        storage.get_document_pages(doc_id, owner)
    assert expired_read.value.status_code == 410
    assert expired_read.value.error_code == "DOCUMENT_EXPIRED"

    with pytest.raises(DocumentError) as expired_write:
        storage.save_extracted_pages(doc_id, owner, [(1, "too late")])
    assert expired_write.value.status_code == 410
    assert expired_write.value.error_code == "DOCUMENT_EXPIRED"


def test_partial_page_save_error_rolls_back_atomically(tmp_path: Path) -> None:
    storage = DocumentStorage(tmp_path / "uploads", tmp_path / "data" / "docscholar.db")
    token = str(uuid4())
    doc_id = str(uuid4())
    now = datetime.now(timezone.utc)
    record = DocumentRecord(
        document_id=doc_id,
        session_token=token,
        original_name="rollback.pdf",
        storage_path=str(tmp_path / "uploads" / f"{doc_id}.pdf"),
        file_size_bytes=50,
        page_count=2,
        status="uploaded",
        created_at=now.isoformat(),
        expires_at=(now + timedelta(hours=24)).isoformat(),
    )
    storage.register_document(
        record, max_documents_per_session=10, max_session_storage_bytes=50 * 1024 * 1024
    )

    # Duplicate page_number=1 triggers a PRIMARY KEY constraint failure mid-batch.
    with pytest.raises(sqlite3.IntegrityError):
        storage.save_extracted_pages(
            doc_id,
            token,
            [(1, "Page one"), (1, "Duplicate page one")],
        )

    pages = storage.get_document_pages(doc_id, token)
    assert pages == []
