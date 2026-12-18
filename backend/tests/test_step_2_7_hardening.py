"""Automated tests for Step 2.7 hardening, cleanup, rate limiting, and integration."""

import asyncio
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import httpx
import pymupdf
from fastapi.testclient import TestClient

from app.api.documents import get_document_storage, get_upload_rate_limiter
from app.core.config import Settings, get_settings
from app.core.rate_limiter import UploadRateLimiter
from app.core.session import SESSION_HEADER_NAME, hash_session_token
from app.core.storage import DocumentRecord, DocumentStorage
from app.main import UploadBodySizeLimitMiddleware, create_app


def _make_pdf(pages: list[str], *, image_pages: set[int] | None = None) -> bytes:
    doc = pymupdf.open()
    try:
        for idx, text in enumerate(pages, start=1):
            page = doc.new_page()
            if text:
                page.insert_text((72, 72), text)
            if image_pages and idx in image_pages:
                pm = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 20, 20), 0)
                pm.set_rect(pm.irect, (100, 140, 200))
                page.insert_image(pymupdf.Rect(72, 140, 152, 220), pixmap=pm)
        return doc.tobytes()
    finally:
        doc.close()


def _create_isolated_client(
    tmp_path: Path,
    *,
    max_requests: int = 5,
    window_seconds: int = 60,
    **setting_overrides: object,
) -> tuple[TestClient, Settings, DocumentStorage, UploadRateLimiter]:
    upload_dir = tmp_path / "uploads"
    db_path = tmp_path / "data" / "docscholar.db"
    settings = Settings(
        _env_file=None,
        upload_dir=upload_dir,
        database_path=db_path,
        upload_rate_limit_requests=max_requests,
        upload_rate_limit_window_seconds=window_seconds,
        **setting_overrides,
    )
    storage = DocumentStorage(upload_dir, db_path)
    limiter = UploadRateLimiter(
        max_requests=max_requests,
        window_seconds=window_seconds,
        max_keys=100,
    )
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_document_storage] = lambda: storage
    app.dependency_overrides[get_upload_rate_limiter] = lambda: limiter
    return TestClient(app), settings, storage, limiter


def test_session_token_hashing_and_legacy_migration(tmp_path: Path) -> None:
    db_path = tmp_path / "data" / "docscholar.db"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    raw_uuid = str(uuid4())
    now = datetime.now(timezone.utc)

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
            "INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "legacy-1",
                raw_uuid,
                "legacy.pdf",
                str(tmp_path / "uploads" / "legacy-1.pdf"),
                100,
                1,
                "extracted",
                now.isoformat(),
                (now + timedelta(hours=24)).isoformat(),
            ),
        )
        conn.commit()
    finally:
        conn.close()

    storage = DocumentStorage(tmp_path / "uploads", db_path)
    storage.initialize()
    storage.initialize()  # Idempotent

    conn = sqlite3.connect(db_path)
    try:
        stored_token = conn.execute(
            "SELECT session_token FROM documents WHERE document_id = 'legacy-1'"
        ).fetchone()[0]
    finally:
        conn.close()

    assert stored_token == hash_session_token(raw_uuid)
    assert stored_token != raw_uuid


def test_expiration_cleanup_preserves_active_and_extracting_and_handles_missing_file(
    tmp_path: Path,
) -> None:
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    storage = DocumentStorage(upload_dir, tmp_path / "data" / "docscholar.db")
    token = str(uuid4())
    now = datetime.now(timezone.utc)

    expired_file = upload_dir / "exp-1.pdf"
    expired_file.write_bytes(b"%PDF-1.4")
    active_file = upload_dir / "act-1.pdf"
    active_file.write_bytes(b"%PDF-1.4")

    records = [
        DocumentRecord(
            document_id="exp-1",
            session_token=token,
            original_name="expired.pdf",
            storage_path=str(expired_file),
            file_size_bytes=8,
            page_count=1,
            status="extracted",
            created_at=(now - timedelta(hours=25)).isoformat(),
            expires_at=(now - timedelta(hours=1)).isoformat(),
        ),
        DocumentRecord(
            document_id="exp-missing-file",
            session_token=token,
            original_name="missing.pdf",
            storage_path=str(upload_dir / "does-not-exist.pdf"),
            file_size_bytes=8,
            page_count=1,
            status="extracted",
            created_at=(now - timedelta(hours=25)).isoformat(),
            expires_at=(now - timedelta(hours=1)).isoformat(),
        ),
        DocumentRecord(
            document_id="exp-extracting",
            session_token=token,
            original_name="inflight.pdf",
            storage_path=str(upload_dir / "inflight.pdf"),
            file_size_bytes=8,
            page_count=1,
            status="extracting",
            created_at=(now - timedelta(hours=25)).isoformat(),
            expires_at=(now - timedelta(hours=1)).isoformat(),
        ),
        DocumentRecord(
            document_id="act-1",
            session_token=token,
            original_name="active.pdf",
            storage_path=str(active_file),
            file_size_bytes=8,
            page_count=1,
            status="extracted",
            created_at=now.isoformat(),
            expires_at=(now + timedelta(hours=24)).isoformat(),
        ),
    ]
    for rec in records:
        inserted, err = storage.register_document(
            rec, max_documents_per_session=1, max_session_storage_bytes=1024
        )
        # Expired docs do not consume the 1-document quota.
        assert inserted is True, f"Failed for {rec.document_id}: {err}"

    storage.save_extracted_pages("act-1", token, [(1, "active text")])

    removed = storage.cleanup_expired_documents(now_utc=now)
    assert removed == 2
    assert not expired_file.exists()
    assert active_file.exists()

    conn = sqlite3.connect(storage.database_path)
    try:
        remaining_ids = {
            row[0] for row in conn.execute("SELECT document_id FROM documents").fetchall()
        }
    finally:
        conn.close()
    assert remaining_ids == {"exp-extracting", "act-1"}


def test_request_body_size_limit_with_and_without_content_length(tmp_path: Path) -> None:
    client, _settings, _storage, _limiter = _create_isolated_client(
        tmp_path,
        max_file_size_mb=1,
        upload_multipart_overhead_bytes=1024,
    )
    token = str(uuid4())
    oversized = b"%PDF-1.4\n" + (b"x" * (1024 * 1024 + 4096))

    # 1. With Content-Length header
    res = client.post(
        "/api/documents/upload",
        headers={SESSION_HEADER_NAME: token, "Origin": "http://localhost:5173"},
        files={"file": ("big.pdf", oversized, "application/pdf")},
    )
    assert res.status_code == 413
    assert res.json()["detail"]["error_code"] == "REQUEST_BODY_TOO_LARGE"
    assert res.headers.get("access-control-allow-origin") == "http://localhost:5173"

    # 2. Directly exercise middleware without Content-Length header (chunked stream)
    async def _run_chunked() -> int:
        status_code = 0

        async def _dummy_app(_scope, receive, _send) -> None:
            while True:
                msg = await receive()
                if not msg.get("more_body", False):
                    break

        middleware = UploadBodySizeLimitMiddleware(_dummy_app, max_body_bytes=100)
        chunks = [b"a" * 60, b"b" * 60]
        idx = 0

        async def _receive() -> dict:
            nonlocal idx
            chunk = chunks[idx]
            idx += 1
            return {"type": "http.request", "body": chunk, "more_body": idx < len(chunks)}

        async def _send(message: dict) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]

        await middleware(
            {
                "type": "http",
                "method": "POST",
                "path": "/api/documents/upload",
                "headers": [],
            },
            _receive,
            _send,
        )
        return status_code

    assert asyncio.run(_run_chunked()) == 413


def test_rate_limiter_session_ip_and_bounded_keys() -> None:
    limiter = UploadRateLimiter(max_requests=2, window_seconds=60, max_keys=4)

    assert limiter.check_and_record(session_key="s1", client_ip="1.1.1.1", now=0.0) == (True, 0)
    assert limiter.check_and_record(session_key="s1", client_ip="1.1.1.1", now=1.0) == (True, 0)

    allowed, retry_after = limiter.check_and_record(session_key="s1", client_ip="1.1.1.1", now=2.0)
    assert allowed is False
    assert retry_after >= 1

    # Different session from same IP is still blocked by IP bucket.
    allowed_same_ip, _ = limiter.check_and_record(session_key="s2", client_ip="1.1.1.1", now=2.0)
    assert allowed_same_ip is False

    # Bounded key growth evicts oldest entries.
    limiter.check_and_record(session_key="s3", client_ip="2.2.2.2", now=3.0)
    limiter.check_and_record(session_key="s4", client_ip="3.3.3.3", now=4.0)
    limiter.check_and_record(session_key="s5", client_ip="4.4.4.4", now=5.0)
    assert limiter.tracked_key_count() <= 4


def test_upload_endpoint_returns_429_and_ignores_spoofed_forwarded_ip(tmp_path: Path) -> None:
    client, _settings, _storage, _limiter = _create_isolated_client(
        tmp_path, max_requests=2, window_seconds=60
    )
    pdf_bytes = _make_pdf(["Valid selectable text with more than thirty characters inside."])

    for i in range(2):
        res = client.post(
            "/api/documents/upload",
            headers={
                SESSION_HEADER_NAME: str(uuid4()),
                "X-Forwarded-For": f"10.0.0.{i + 1}",
            },
            files={"file": (f"ok_{i}.pdf", pdf_bytes, "application/pdf")},
        )
        assert res.status_code == 201

    blocked = client.post(
        "/api/documents/upload",
        headers={
            SESSION_HEADER_NAME: str(uuid4()),
            "X-Forwarded-For": "203.0.113.99",
        },
        files={"file": ("blocked.pdf", pdf_bytes, "application/pdf")},
    )
    assert blocked.status_code == 429
    assert blocked.headers.get("retry-after") is not None
    assert blocked.json()["detail"]["error_code"] == "RATE_LIMIT_EXCEEDED"


def test_full_integration_and_persistence_across_restart(tmp_path: Path) -> None:
    upload_dir = tmp_path / "uploads"
    db_path = tmp_path / "data" / "docscholar.db"
    settings = Settings(
        _env_file=None,
        upload_dir=upload_dir,
        database_path=db_path,
    )
    token = str(uuid4())
    pdf_bytes = _make_pdf(
        [
            "Page one has plenty of selectable text for integration testing.",
            "",
            "Page three also has plenty of selectable text for integration testing.",
        ],
        image_pages={2},
    )

    async def _run() -> str:
        app1 = create_app(settings)
        storage1 = DocumentStorage(upload_dir, db_path)
        limiter1 = UploadRateLimiter(max_requests=10, window_seconds=60)
        app1.dependency_overrides[get_settings] = lambda: settings
        app1.dependency_overrides[get_document_storage] = lambda: storage1
        app1.dependency_overrides[get_upload_rate_limiter] = lambda: limiter1

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app1), base_url="http://testserver"
        ) as c1:
            assert (await c1.get("/health")).status_code == 200
            up = await c1.post(
                "/api/documents/upload",
                headers={SESSION_HEADER_NAME: token},
                files={"file": ("integration.pdf", pdf_bytes, "application/pdf")},
            )
            assert up.status_code == 201
            body = up.json()
            assert body["page_count"] == 3
            assert body["usable_pages"] == 2
            assert body["skipped_pages"] == 1
            assert body["skipped_page_numbers"] == [2]
            return body["document_id"]

    doc_id = asyncio.run(_run())

    # Simulate restart with a brand new DocumentStorage instance.
    restarted_storage = DocumentStorage(upload_dir, db_path)
    pages = restarted_storage.get_document_pages(doc_id, token)
    assert [p.page_number for p in pages] == [1, 2, 3]
    assert pages[0].is_usable is True
    assert pages[1].is_usable is False
    assert pages[1].skip_reason == "IMAGE_ONLY_PAGE"
    assert pages[2].is_usable is True


def test_startup_recovery_clears_interrupted_extractions_and_allows_cleanup(
    tmp_path: Path,
) -> None:
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    storage = DocumentStorage(upload_dir, tmp_path / "data" / "docscholar.db")
    token = str(uuid4())
    now = datetime.now(timezone.utc)

    stale_pdf = upload_dir / "stale-1.pdf"
    stale_pdf.write_bytes(b"%PDF-1.4")
    record = DocumentRecord(
        document_id="stale-1",
        session_token=token,
        original_name="crashed.pdf",
        storage_path=str(stale_pdf),
        file_size_bytes=8,
        page_count=1,
        status="extracting",
        created_at=(now - timedelta(hours=25)).isoformat(),
        expires_at=(now - timedelta(hours=1)).isoformat(),
    )
    inserted, _ = storage.register_document(
        record, max_documents_per_session=1, max_session_storage_bytes=1024
    )
    assert inserted is True

    recovered = storage.recover_interrupted_extractions()
    assert recovered == 1
    assert not stale_pdf.exists()

    removed = storage.cleanup_expired_documents(now_utc=now)
    assert removed == 1
