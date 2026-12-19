"""Centralized application configuration loaded via Pydantic Settings.

Environment variables override defaults, and `.env` is resolved relative
to the `backend/` directory so loading works from any working directory.
"""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_ENV_FILE = BACKEND_DIR / ".env"
BYTES_PER_MB = 1024 * 1024


class Settings(BaseSettings):
    """Validated runtime settings for the DocScholar AI backend."""

    model_config = SettingsConfigDict(
        env_file=DEFAULT_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    allowed_origins: str = "http://localhost:5173"

    max_file_size_mb: int = Field(default=10, gt=0)
    max_pdf_pages: int = Field(default=100, gt=0)
    min_page_text_chars: int = Field(default=30, gt=0)
    max_documents_per_session: int = Field(default=10, gt=0)
    max_session_storage_mb: int = Field(default=50, gt=0)
    session_ttl_hours: int = Field(default=24, gt=0)

    # Step 2.7 reliability & security limits
    upload_multipart_overhead_bytes: int = Field(default=BYTES_PER_MB, gt=0)
    cleanup_interval_seconds: int = Field(default=300, gt=0)
    upload_rate_limit_requests: int = Field(default=5, gt=0)
    upload_rate_limit_window_seconds: int = Field(default=60, gt=0)
    rate_limit_max_keys: int = Field(default=10_000, gt=0)

    upload_dir: Path = Field(default=BACKEND_DIR / "uploads")
    database_path: Path = Field(default=BACKEND_DIR / "data" / "docscholar.db")

    # Keep the provider credential on the backend and out of logs/responses.
    gemini_api_key: SecretStr | None = None
    gemini_model: str = Field(default="gemini-3.5-flash-lite", min_length=1)
    gemini_timeout_seconds: int = Field(default=30, gt=0, le=120)
    qa_max_context_chars: int = Field(default=60_000, gt=0, le=100_000)
    qa_rate_limit_requests: int = Field(default=10, gt=0)
    qa_rate_limit_window_seconds: int = Field(default=60, gt=0)

    @field_validator("allowed_origins")
    @classmethod
    def validate_allowed_origins(cls, value: str) -> str:
        origins = [origin.strip() for origin in value.split(",") if origin.strip()]
        if not origins:
            raise ValueError("ALLOWED_ORIGINS must contain at least one valid origin.")
        if "*" in origins:
            raise ValueError("Wildcard '*' is not permitted in ALLOWED_ORIGINS.")
        return ",".join(origins)

    @field_validator("upload_dir", "database_path")
    @classmethod
    def resolve_storage_path(cls, value: Path) -> Path:
        if value.is_absolute():
            return value
        return (BACKEND_DIR / value).resolve()

    @property
    def allowed_origins_list(self) -> list[str]:
        """Return parsed CORS origins as a clean list."""
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]

    @property
    def max_file_size_bytes(self) -> int:
        return self.max_file_size_mb * BYTES_PER_MB

    @property
    def max_session_storage_bytes(self) -> int:
        return self.max_session_storage_mb * BYTES_PER_MB

    @property
    def max_upload_request_bytes(self) -> int:
        return self.max_file_size_bytes + self.upload_multipart_overhead_bytes


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance for the running process."""
    return Settings()
