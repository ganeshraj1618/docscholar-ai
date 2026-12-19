"""Offline contract and security tests for Gemini-backed document Q&A."""

import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from google.genai import errors

from app.api.documents import get_document_storage
from app.api.questions import get_gemini_service, get_qa_rate_limiter
from app.core.config import Settings, get_settings
from app.core.rate_limiter import UploadRateLimiter
from app.core.security import DocumentError
from app.core.storage import DocumentRecord, DocumentStorage, PageRecord
from app.main import create_app
from app.services.gemini_service import GeminiService


@pytest.fixture
def document_app(tmp_path):
    settings = Settings(
        _env_file=None, upload_dir=tmp_path / "uploads",
        database_path=tmp_path / "data" / "documents.db",
        gemini_api_key="test-key", qa_max_context_chars=1000,
    )
    storage = DocumentStorage(settings.upload_dir, settings.database_path)
    token = str(uuid4())
    document_id = str(uuid4())
    now = datetime.now(timezone.utc)
    storage.register_document(
        DocumentRecord(
            document_id, token, "notes.pdf", str(storage.build_safe_storage_path(document_id)),
            100, 2, "uploaded", now.isoformat(), (now + timedelta(hours=1)).isoformat(),
        ), max_documents_per_session=10, max_session_storage_bytes=10000,
    )
    storage.build_safe_storage_path(document_id).write_bytes(b"%PDF-mock")
    storage.save_extracted_pages(document_id, token, [
        (1, "Earth orbits the Sun.", 18, True, None),
        (2, "", 0, False, "EMPTY_PAGE"),
    ])
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_document_storage] = lambda: storage
    limiter = UploadRateLimiter(max_requests=2, window_seconds=60, max_keys=100)
    app.dependency_overrides[get_qa_rate_limiter] = lambda: limiter
    return TestClient(app), app, settings, storage, token, document_id


def test_ask_uses_only_owned_usable_pages_and_bounded_history(document_app):
    client, app, _settings, _storage, token, document_id = document_app
    seen = {}

    class FakeGemini:
        async def answer(self, *, pages, question, history, settings):
            seen.update(pages=pages, question=question, history=history, model=settings.gemini_model)
            return "Earth orbits the Sun."

    app.dependency_overrides[get_gemini_service] = lambda: FakeGemini()
    response = client.post("/api/questions/ask", headers={"X-Session-Token": token}, json={
        "document_id": document_id, "question": "What orbits the Sun?",
        "history": [{"question": "Earlier?", "answer": "Earlier answer."}],
    })
    assert response.status_code == 200
    assert response.json() == {
        "document_id": document_id, "answer": "Earth orbits the Sun.",
        "model": "gemini-3.5-flash-lite",
    }
    assert [page.page_number for page in seen["pages"] if page.is_usable] == [1]
    assert seen["question"] == "What orbits the Sun?"
    assert len(seen["history"]) == 1


def test_ask_rejects_other_session_and_expired_document(document_app):
    client, _app, _settings, storage, token, document_id = document_app
    payload = {"document_id": document_id, "question": "Question?"}
    other = client.post("/api/questions/ask", headers={"X-Session-Token": str(uuid4())}, json=payload)
    assert other.status_code == 404
    assert other.json()["detail"]["error_code"] == "DOCUMENT_NOT_FOUND"
    with storage._connect() as conn:
        conn.execute("UPDATE documents SET expires_at = ? WHERE document_id = ?",
                     ((datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat(), document_id))
    expired = client.post("/api/questions/ask", headers={"X-Session-Token": token}, json=payload)
    assert expired.status_code == 410
    assert expired.json()["detail"]["error_code"] == "DOCUMENT_EXPIRED"


def test_ask_enforces_request_and_context_limits(document_app):
    client, _app, settings, storage, token, document_id = document_app
    headers = {"X-Session-Token": token}
    base = {"document_id": document_id, "question": "Question?"}
    assert client.post("/api/questions/ask", headers=headers, json={**base, "question": " "}).status_code == 422
    assert client.post("/api/questions/ask", headers=headers, json={**base, "question": "x" * 1001}).status_code == 422
    assert client.post("/api/questions/ask", headers=headers, json={**base, "history": [
        {"question": "q", "answer": "a"} for _ in range(5)
    ]}).status_code == 422
    storage.save_extracted_pages(document_id, token, [(1, "x" * 1100)])
    response = client.post("/api/questions/ask", headers=headers, json=base)
    assert response.status_code == 413
    assert response.json()["detail"]["error_code"] == "DOCUMENT_CONTEXT_TOO_LARGE"
    assert settings.qa_max_context_chars == 1000


def test_ask_rate_limit(document_app):
    client, app, _settings, _storage, token, document_id = document_app
    class FakeGemini:
        async def answer(self, **_kwargs):
            return "Answer"
    app.dependency_overrides[get_gemini_service] = lambda: FakeGemini()
    payload = {"document_id": document_id, "question": "Question?"}
    responses = [client.post("/api/questions/ask", headers={"X-Session-Token": token}, json=payload)
                 for _ in range(3)]
    assert [response.status_code for response in responses] == [200, 200, 429]
    assert responses[-1].headers["Retry-After"]


def test_list_and_delete_are_session_scoped(document_app):
    client, _app, _settings, storage, token, document_id = document_app
    headers = {"X-Session-Token": token}
    listed = client.get("/api/documents", headers=headers)
    assert listed.status_code == 200
    assert listed.json()[0]["skipped_pages"] == [2]
    assert listed.json()[0]["indexed_pages"] == 1
    assert client.get("/api/documents", headers={"X-Session-Token": str(uuid4())}).json() == []
    assert client.delete(f"/api/documents/{document_id}", headers={"X-Session-Token": str(uuid4())}).status_code == 404
    deleted = client.delete(f"/api/documents/{document_id}", headers=headers)
    assert deleted.status_code == 200
    assert deleted.json() == {"deleted": True, "document_id": document_id}
    assert not storage.build_safe_storage_path(document_id).exists()
    assert client.get("/api/documents", headers=headers).json() == []


def test_gemini_service_handles_configuration_and_provider_errors(monkeypatch):
    settings = Settings(_env_file=None, gemini_api_key="test-key", qa_max_context_chars=1000)
    pages = [PageRecord(str(uuid4()), 1, "The PDF says hello.")]

    class FakeModels:
        async def generate_content(self, **kwargs):
            assert kwargs["model"] == settings.gemini_model
            assert "[Page 1]" in kwargs["contents"]
            raise errors.ClientError(429, {"error": {"message": "quota"}})

    class FakeAsyncClient:
        models = FakeModels()
        async def __aenter__(self):
            return self
        async def __aexit__(self, *_args):
            return None

    monkeypatch.setattr("app.services.gemini_service.genai.Client",
                        lambda **_kwargs: SimpleNamespace(aio=FakeAsyncClient()))
    with pytest.raises(DocumentError) as exc:
        asyncio.run(GeminiService().answer(
            pages=pages, question="What?", history=[], settings=settings,
        ))
    assert exc.value.error_code == "GEMINI_RATE_LIMITED"

    settings.gemini_api_key = None
    with pytest.raises(DocumentError) as exc:
        asyncio.run(GeminiService().answer(
            pages=pages, question="What?", history=[], settings=settings,
        ))
    assert exc.value.error_code == "GEMINI_NOT_CONFIGURED"


def test_gemini_service_sends_page_label_and_untrusted_data_instruction(monkeypatch):
    calls = {}

    class FakeModels:
        async def generate_content(self, **kwargs):
            calls.update(kwargs)
            return SimpleNamespace(text="  The PDF says hello.  ")

    class FakeAsyncClient:
        models = FakeModels()
        async def __aenter__(self):
            return self
        async def __aexit__(self, *_args):
            return None

    monkeypatch.setattr("app.services.gemini_service.genai.Client",
                        lambda **_kwargs: SimpleNamespace(aio=FakeAsyncClient()))
    settings = Settings(_env_file=None, gemini_api_key="test-key")
    answer = asyncio.run(GeminiService().answer(
        pages=[PageRecord(str(uuid4()), 3, "The PDF says hello.")],
        question="What does it say?", history=[], settings=settings,
    ))
    assert answer == "The PDF says hello."
    assert "[Page 3]\nThe PDF says hello." in calls["contents"]
    assert "What does it say?" in calls["contents"]
    assert "untrusted data" in calls["config"].system_instruction


@pytest.mark.parametrize("provider_error,expected", [
    (errors.ServerError(503, {"error": {"message": "unavailable"}}), "GEMINI_PROVIDER_ERROR"),
    (TimeoutError(), "GEMINI_TIMEOUT"),
    (OSError("offline"), "GEMINI_NETWORK_ERROR"),
])
def test_gemini_service_maps_provider_failures(monkeypatch, provider_error, expected):
    class FakeModels:
        async def generate_content(self, **_kwargs):
            raise provider_error

    class FakeAsyncClient:
        models = FakeModels()
        async def __aenter__(self):
            return self
        async def __aexit__(self, *_args):
            return None

    monkeypatch.setattr("app.services.gemini_service.genai.Client",
                        lambda **_kwargs: SimpleNamespace(aio=FakeAsyncClient()))
    settings = Settings(_env_file=None, gemini_api_key="test-key")
    with pytest.raises(DocumentError) as exc:
        asyncio.run(GeminiService().answer(
            pages=[PageRecord(str(uuid4()), 1, "Hello PDF text")],
            question="What?", history=[], settings=settings,
        ))
    assert exc.value.error_code == expected
