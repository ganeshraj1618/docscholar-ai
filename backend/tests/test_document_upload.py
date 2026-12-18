"""Automated tests for POST /api/documents/upload (Step 2.4)."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from uuid import UUID, uuid4

import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.api.documents import get_document_storage
from app.core.config import Settings, get_settings
from app.core.rate_limiter import UploadRateLimiter
from app.core.session import SESSION_HEADER_NAME, hash_session_token
from app.core.storage import DocumentStorage
from app.main import create_app


def _make_pdf_bytes(
    *,
    num_pages: int = 1,
    text_prefix: str = "DocScholar valid selectable text content for testing page",
    encrypt_password: str | None = None,
    pad_bytes: int = 0,
) -> bytes:
    """Generate a small valid PDF in memory using PyMuPDF."""
    doc = pymupdf.open()
    try:
        for i in range(num_pages):
            page = doc.new_page()
            page.insert_text((72, 72), f"{text_prefix} {i + 1}")
        if pad_bytes > 0:
            doc.set_metadata({"keywords": "x" * pad_bytes})
        save_kwargs = {}
        if encrypt_password:
            save_kwargs = {
                "encryption": pymupdf.PDF_ENCRYPT_AES_256,
                "user_pw": encrypt_password,
                "owner_pw": f"{encrypt_password}-owner",
            }
        return doc.tobytes(**save_kwargs)
    finally:
        doc.close()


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
    from app.api.documents import get_upload_rate_limiter

    storage = DocumentStorage(upload_dir, db_path)
    limiter = UploadRateLimiter(max_requests=100, window_seconds=60, max_keys=1000)
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_document_storage] = lambda: storage
    app.dependency_overrides[get_upload_rate_limiter] = lambda: limiter
    return TestClient(app), settings, storage


def _auth_header(token: str | None = None) -> dict[str, str]:
    return {SESSION_HEADER_NAME: token or str(uuid4())}


def test_upload_valid_pdf_succeeds_and_hides_internal_fields(tmp_path: Path) -> None:
    client, _settings, storage = _create_isolated_client(tmp_path)
    token = str(uuid4())
    pdf_bytes = _make_pdf_bytes(num_pages=3)

    response = client.post(
        "/api/documents/upload",
        headers=_auth_header(token),
        files={"file": ("Lecture Notes.pdf", pdf_bytes, "application/octet-stream")},
    )

    assert response.status_code == 201
    body = response.json()
    assert UUID(body["document_id"]).version == 4
    assert body["original_name"] == "Lecture Notes.pdf"
    assert body["file_size_bytes"] == len(pdf_bytes)
    assert body["page_count"] == 3
    assert body["status"] == "extracted"
    assert "storage_path" not in body
    assert "extracted_text" not in body
    assert "session_token" not in body
    assert token not in response.text
    assert str(storage.upload_dir) not in response.text

    uploaded_at = datetime.fromisoformat(body["uploaded_at"])
    expires_at = datetime.fromisoformat(body["expires_at"])
    assert (expires_at - uploaded_at).total_seconds() == pytest.approx(24 * 3600, abs=2)

    stored_path = storage.upload_dir / f"{body['document_id']}.pdf"
    assert stored_path.exists()
    assert stored_path.read_bytes() == pdf_bytes

    conn = sqlite3.connect(storage.database_path)
    try:
        row = conn.execute(
            "SELECT document_id, session_token, original_name, storage_path, file_size_bytes, page_count FROM documents"
        ).fetchone()
    finally:
        conn.close()

    assert row is not None
    assert row[0] == body["document_id"]
    assert row[1] == hash_session_token(token)
    assert row[1] != token
    assert row[2] == "Lecture Notes.pdf"
    assert row[3] == str(stored_path)
    assert row[4] == len(pdf_bytes)
    assert row[5] == 3


def test_upload_rejects_missing_and_invalid_session_tokens(tmp_path: Path) -> None:
    client, _settings, storage = _create_isolated_client(tmp_path)
    pdf_bytes = _make_pdf_bytes()

    missing = client.post(
        "/api/documents/upload",
        files={"file": ("sample.pdf", pdf_bytes, "application/pdf")},
    )
    assert missing.status_code == 401
    assert missing.json()["detail"]["error_code"] == "INVALID_SESSION_TOKEN"

    invalid = client.post(
        "/api/documents/upload",
        headers=_auth_header("invalid-token"),
        files={"file": ("sample.pdf", pdf_bytes, "application/pdf")},
    )
    assert invalid.status_code == 401
    assert invalid.json()["detail"]["error_code"] == "INVALID_SESSION_TOKEN"
    assert not storage.upload_dir.exists() or list(storage.upload_dir.iterdir()) == []


def test_upload_rejects_empty_file_and_cleans_up(tmp_path: Path) -> None:
    client, _settings, storage = _create_isolated_client(tmp_path)

    response = client.post(
        "/api/documents/upload",
        headers=_auth_header(),
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )

    assert response.status_code == 400
    assert response.json()["detail"]["error_code"] == "EMPTY_FILE"
    assert list(storage.upload_dir.glob("*.pdf")) == []


def test_upload_rejects_non_pdf_extension(tmp_path: Path) -> None:
    client, _settings, storage = _create_isolated_client(tmp_path)
    pdf_bytes = _make_pdf_bytes()

    response = client.post(
        "/api/documents/upload",
        headers=_auth_header(),
        files={"file": ("notes.txt", pdf_bytes, "application/pdf")},
    )

    assert response.status_code == 400
    assert response.json()["detail"]["error_code"] == "INVALID_FILE_EXTENSION"
    assert not storage.upload_dir.exists() or list(storage.upload_dir.iterdir()) == []


def test_upload_rejects_fake_signature_and_corrupted_pdf_and_cleans_up(tmp_path: Path) -> None:
    client, _settings, storage = _create_isolated_client(tmp_path)

    fake_sig = client.post(
        "/api/documents/upload",
        headers=_auth_header(),
        files={"file": ("fake.pdf", b"not a real pdf at all", "application/pdf")},
    )
    assert fake_sig.status_code == 400
    assert fake_sig.json()["detail"]["error_code"] == "INVALID_PDF"

    corrupted = client.post(
        "/api/documents/upload",
        headers=_auth_header(),
        files={"file": ("broken.pdf", b"%PDF-1.7\n%%corrupted garbage bytes", "application/pdf")},
    )
    assert corrupted.status_code == 400
    assert corrupted.json()["detail"]["error_code"] == "INVALID_PDF"
    assert list(storage.upload_dir.glob("*.pdf")) == []


def test_upload_rejects_oversized_pdf_and_cleans_up(tmp_path: Path) -> None:
    client, _settings, storage = _create_isolated_client(tmp_path)
    oversized = b"%PDF-1.4\n" + (b"0" * (10 * 1024 * 1024 + 1024))

    response = client.post(
        "/api/documents/upload",
        headers=_auth_header(),
        files={"file": ("huge.pdf", oversized, "application/pdf")},
    )

    assert response.status_code == 413
    assert response.json()["detail"]["error_code"] == "FILE_TOO_LARGE"
    assert list(storage.upload_dir.glob("*.pdf")) == []


def test_upload_rejects_password_protected_pdf_and_cleans_up(tmp_path: Path) -> None:
    client, _settings, storage = _create_isolated_client(tmp_path)
    encrypted_pdf = _make_pdf_bytes(encrypt_password="secret")

    response = client.post(
        "/api/documents/upload",
        headers=_auth_header(),
        files={"file": ("locked.pdf", encrypted_pdf, "application/pdf")},
    )

    assert response.status_code == 422
    assert response.json()["detail"]["error_code"] == "ENCRYPTED_PDF_NOT_SUPPORTED"
    assert list(storage.upload_dir.glob("*.pdf")) == []


def test_upload_rejects_pdf_exceeding_page_limit_and_cleans_up(tmp_path: Path) -> None:
    client, _settings, storage = _create_isolated_client(tmp_path)
    too_many_pages = _make_pdf_bytes(num_pages=101)

    response = client.post(
        "/api/documents/upload",
        headers=_auth_header(),
        files={"file": ("long.pdf", too_many_pages, "application/pdf")},
    )

    assert response.status_code == 422
    assert response.json()["detail"]["error_code"] == "PDF_PAGE_LIMIT_EXCEEDED"
    assert list(storage.upload_dir.glob("*.pdf")) == []


def test_session_document_count_limit_and_isolation(tmp_path: Path) -> None:
    client, _settings, storage = _create_isolated_client(tmp_path, max_documents_per_session=2)
    session_a = str(uuid4())
    session_b = str(uuid4())
    pdf_bytes = _make_pdf_bytes()

    for idx in range(2):
        res = client.post(
            "/api/documents/upload",
            headers=_auth_header(session_a),
            files={"file": (f"a_{idx}.pdf", pdf_bytes, "application/pdf")},
        )
        assert res.status_code == 201

    blocked = client.post(
        "/api/documents/upload",
        headers=_auth_header(session_a),
        files={"file": ("a_overflow.pdf", pdf_bytes, "application/pdf")},
    )
    assert blocked.status_code == 409
    assert blocked.json()["detail"]["error_code"] == "SESSION_DOCUMENT_LIMIT_EXCEEDED"

    # A different session has its own independent quota.
    other = client.post(
        "/api/documents/upload",
        headers=_auth_header(session_b),
        files={"file": ("b_0.pdf", pdf_bytes, "application/pdf")},
    )
    assert other.status_code == 201
    assert len(list(storage.upload_dir.glob("*.pdf"))) == 3


def test_session_storage_limit_enforced_and_cleaned_up(tmp_path: Path) -> None:
    client, _settings, storage = _create_isolated_client(
        tmp_path, max_file_size_mb=1, max_session_storage_mb=1
    )
    session = str(uuid4())
    # Each PDF is slightly over 600 KB; two combined exceed 1 MB.
    medium_pdf = _make_pdf_bytes(pad_bytes=620 * 1024)
    assert 600 * 1024 < len(medium_pdf) < 1024 * 1024

    first = client.post(
        "/api/documents/upload",
        headers=_auth_header(session),
        files={"file": ("one.pdf", medium_pdf, "application/pdf")},
    )
    assert first.status_code == 201

    second = client.post(
        "/api/documents/upload",
        headers=_auth_header(session),
        files={"file": ("two.pdf", medium_pdf, "application/pdf")},
    )
    assert second.status_code == 409
    assert second.json()["detail"]["error_code"] == "SESSION_STORAGE_LIMIT_EXCEEDED"
    assert len(list(storage.upload_dir.glob("*.pdf"))) == 1


def test_malicious_filenames_are_sanitized_and_never_used_as_paths(tmp_path: Path) -> None:
    client, _settings, storage = _create_isolated_client(tmp_path)
    pdf_bytes = _make_pdf_bytes()

    posix_res = client.post(
        "/api/documents/upload",
        headers=_auth_header(),
        files={"file": ("../../etc/passwd.pdf", pdf_bytes, "application/pdf")},
    )
    assert posix_res.status_code == 201
    assert posix_res.json()["original_name"] == "passwd.pdf"

    win_res = client.post(
        "/api/documents/upload",
        headers=_auth_header(),
        files={"file": ("..\\..\\evil$name!.pdf", pdf_bytes, "application/pdf")},
    )
    assert win_res.status_code == 201
    assert win_res.json()["original_name"] == "evil_name_.pdf"

    stored_files = {p.name for p in storage.upload_dir.glob("*.pdf")}
    assert stored_files == {
        f"{posix_res.json()['document_id']}.pdf",
        f"{win_res.json()['document_id']}.pdf",
    }


def test_concurrent_uploads_respect_session_document_limit(tmp_path: Path) -> None:
    client, _settings, storage = _create_isolated_client(tmp_path, max_documents_per_session=3)
    session = str(uuid4())
    pdf_bytes = _make_pdf_bytes()

    def _upload_one(index: int) -> int:
        res = client.post(
            "/api/documents/upload",
            headers=_auth_header(session),
            files={"file": (f"concurrent_{index}.pdf", pdf_bytes, "application/pdf")},
        )
        return res.status_code

    with ThreadPoolExecutor(max_workers=6) as pool:
        statuses = list(pool.map(_upload_one, range(6)))

    assert statuses.count(201) == 3
    assert statuses.count(409) == 3
    assert len(list(storage.upload_dir.glob("*.pdf"))) == 3


def test_failed_database_registration_cleans_up_temp_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _settings, storage = _create_isolated_client(tmp_path)
    pdf_bytes = _make_pdf_bytes()

    def _boom(*_args: object, **_kwargs: object) -> tuple[bool, str | None]:
        raise sqlite3.OperationalError("simulated db failure")

    monkeypatch.setattr(storage, "register_document", _boom)

    response = client.post(
        "/api/documents/upload",
        headers=_auth_header(),
        files={"file": ("db_fail.pdf", pdf_bytes, "application/pdf")},
    )

    assert response.status_code == 500
    assert response.json()["detail"]["error_code"] == "STORAGE_ERROR"
    assert "simulated db failure" not in response.text
    assert list(storage.upload_dir.glob("*.pdf")) == []
