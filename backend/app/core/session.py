"""Anonymous session token validation dependency for FastAPI routes.

Validates the `X-Session-Token` header as a canonical UUID v4 string without
logging raw token values.
"""

import hashlib
from uuid import UUID

from fastapi import Header, HTTPException, status

SESSION_HEADER_NAME = "X-Session-Token"


def hash_session_token(session_token: str) -> str:
    """Return a deterministic SHA-256 hex digest for storing session ownership."""
    return hashlib.sha256(session_token.strip().lower().encode("utf-8")).hexdigest()


def _unauthorized(message: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail={
            "error_code": "INVALID_SESSION_TOKEN",
            "message": message,
        },
    )


def require_session_token(
    session_token: str | None = Header(default=None, alias=SESSION_HEADER_NAME),
) -> str:
    """FastAPI dependency that returns a normalized UUID v4 session token."""
    if not session_token or not session_token.strip():
        raise _unauthorized("Missing X-Session-Token header.")

    raw_token = session_token.strip()
    try:
        parsed = UUID(raw_token)
    except ValueError as exc:
        raise _unauthorized("Invalid X-Session-Token format. Expected a UUID v4.") from exc

    if parsed.version != 4:
        raise _unauthorized("Invalid X-Session-Token version. Expected a UUID v4.")

    return str(parsed)
