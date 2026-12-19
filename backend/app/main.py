"""FastAPI application entry point for DocScholar AI Backend.

Configures settings-driven CORS middleware, request-body upload size limiting,
lifespan expiration cleanup, document routes, and public GET /health.
"""

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.documents import _cached_storage, router as documents_router
from app.api.questions import router as questions_router
from app.core.config import Settings, get_settings
from app.core.session import SESSION_HEADER_NAME

logger = logging.getLogger(__name__)


class _BodyTooLargeError(Exception):
    """Internal signal raised when streamed upload body exceeds the configured limit."""


class UploadBodySizeLimitMiddleware:
    """Enforce a maximum HTTP request body size for POST /api/documents/upload.

    Rejects oversized requests both via Content-Length (fast path) and by
    counting streamed body bytes (defense when Content-Length is missing or spoofed).
    """

    def __init__(self, app: ASGIApp, max_body_bytes: int) -> None:
        self.app = app
        self.max_body_bytes = max_body_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        method = scope.get("method", "").upper()
        path = scope.get("path", "")
        if not (method == "POST" and path == "/api/documents/upload"):
            await self.app(scope, receive, send)
            return

        # Fast-reject when Content-Length header already exceeds the limit.
        for header_name, header_value in scope.get("headers", []):
            if header_name.lower() == b"content-length":
                try:
                    content_length = int(header_value.decode("ascii"))
                except (UnicodeDecodeError, ValueError):
                    break
                if content_length > self.max_body_bytes:
                    await self._send_413(send)
                    return

        bytes_seen = 0
        response_started = False

        async def limited_receive() -> Message:
            nonlocal bytes_seen
            message = await receive()
            if message["type"] == "http.request":
                body_chunk = message.get("body", b"")
                bytes_seen += len(body_chunk)
                if bytes_seen > self.max_body_bytes:
                    raise _BodyTooLargeError()
            return message

        async def tracked_send(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, tracked_send)
        except _BodyTooLargeError:
            if not response_started:
                await self._send_413(send)

    @staticmethod
    async def _send_413(send: Send) -> None:
        payload = json.dumps(
            {
                "detail": {
                    "error_code": "REQUEST_BODY_TOO_LARGE",
                    "message": "Upload request exceeds the maximum allowed size.",
                }
            }
        ).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(payload)).encode("ascii")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": payload})


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build and configure the FastAPI application instance."""
    active_settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        storage = _cached_storage(
            str(active_settings.upload_dir),
            str(active_settings.database_path),
        )
        storage.initialize()
        try:
            storage.recover_interrupted_extractions()
        except Exception:
            logger.warning("Startup extraction recovery encountered an error.")
        try:
            storage.cleanup_expired_documents()
        except Exception:
            logger.warning("Startup expiration cleanup encountered an error.")

        async def _periodic_cleanup() -> None:
            while True:
                await asyncio.sleep(active_settings.cleanup_interval_seconds)
                try:
                    storage.cleanup_expired_documents()
                except Exception:
                    logger.warning("Periodic expiration cleanup encountered an error.")

        cleanup_task = asyncio.create_task(_periodic_cleanup())
        try:
            yield
        finally:
            cleanup_task.cancel()
            try:
                await cleanup_task
            except asyncio.CancelledError:
                pass

    application = FastAPI(
        title="DocScholar AI Backend",
        description="Document question answering and LaTeX generation API.",
        version="0.1.0",
        lifespan=lifespan,
    )

    # Inner middleware: rejects oversized upload bodies before unbounded multipart spooling.
    application.add_middleware(
        UploadBodySizeLimitMiddleware,
        max_body_bytes=active_settings.max_upload_request_bytes,
    )
    # Outer middleware: ensures CORS headers are attached even on 413 responses.
    application.add_middleware(
        CORSMiddleware,
        allow_origins=active_settings.allowed_origins_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", SESSION_HEADER_NAME],
    )

    application.include_router(documents_router)
    application.include_router(questions_router)

    @application.get("/health", tags=["system"])
    def health_check() -> dict[str, str]:
        """Lightweight liveness check used by the frontend and hosting platform."""
        return {"status": "ok"}

    return application


app = create_app()
