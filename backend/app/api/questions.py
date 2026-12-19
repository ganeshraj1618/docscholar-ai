"""Session-protected question answering for one selected PDF."""

from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException, Request

from app.api.documents import get_document_storage
from app.core.config import Settings, get_settings
from app.core.rate_limiter import UploadRateLimiter
from app.core.security import DocumentError
from app.core.session import hash_session_token, require_session_token
from app.core.storage import DocumentStorage
from app.schemas.question import QuestionRequest, QuestionResponse
from app.services.gemini_service import GeminiService

router = APIRouter(prefix="/api/questions", tags=["questions"])


@lru_cache
def _cached_qa_rate_limiter(requests: int, window: int, max_keys: int) -> UploadRateLimiter:
    return UploadRateLimiter(max_requests=requests, window_seconds=window, max_keys=max_keys)


def get_qa_rate_limiter(settings: Settings = Depends(get_settings)) -> UploadRateLimiter:
    return _cached_qa_rate_limiter(
        settings.qa_rate_limit_requests, settings.qa_rate_limit_window_seconds,
        settings.rate_limit_max_keys,
    )


def get_gemini_service() -> GeminiService:
    return GeminiService()


@router.post("/ask", response_model=QuestionResponse)
async def ask_question(
    payload: QuestionRequest,
    request: Request,
    session_token: str = Depends(require_session_token),
    settings: Settings = Depends(get_settings),
    storage: DocumentStorage = Depends(get_document_storage),
    limiter: UploadRateLimiter = Depends(get_qa_rate_limiter),
    gemini: GeminiService = Depends(get_gemini_service),
) -> QuestionResponse:
    client_ip = request.client.host if request.client else "unknown"
    allowed, retry_after = limiter.check_and_record(
        session_key=hash_session_token(session_token), client_ip=client_ip,
    )
    if not allowed:
        raise HTTPException(429, detail={
            "error_code": "RATE_LIMIT_EXCEEDED", "message": "Too many questions. Please retry later."
        }, headers={"Retry-After": str(retry_after)})
    try:
        pages = storage.get_document_pages(str(payload.document_id), session_token)
        answer = await gemini.answer(
            pages=pages, question=payload.question, history=payload.history, settings=settings,
        )
        return QuestionResponse(
            document_id=str(payload.document_id), answer=answer, model=settings.gemini_model,
        )
    except DocumentError as exc:
        raise HTTPException(exc.status_code, detail={
            "error_code": exc.error_code, "message": exc.message,
        }) from exc
