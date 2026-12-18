"""Tests for centralized Pydantic Settings configuration."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import DEFAULT_ENV_FILE, Settings


def test_default_settings_values(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in (
        "APP_ENV",
        "ALLOWED_ORIGINS",
        "MAX_FILE_SIZE_MB",
        "MAX_PDF_PAGES",
        "MAX_DOCUMENTS_PER_SESSION",
        "MAX_SESSION_STORAGE_MB",
        "SESSION_TTL_HOURS",
        "GEMINI_API_KEY",
    ):
        monkeypatch.delenv(var, raising=False)

    settings = Settings(_env_file=None)

    assert settings.app_env == "development"
    assert settings.allowed_origins_list == ["http://localhost:5173"]
    assert settings.max_file_size_mb == 10
    assert settings.max_pdf_pages == 100
    assert settings.max_documents_per_session == 10
    assert settings.max_session_storage_mb == 50
    assert settings.session_ttl_hours == 24
    assert settings.gemini_api_key is None


def test_environment_variable_overrides_and_secret_masking(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv(
        "ALLOWED_ORIGINS",
        "https://docscholar.vercel.app, http://localhost:5173 ",
    )
    monkeypatch.setenv("MAX_FILE_SIZE_MB", "15")
    monkeypatch.setenv("MAX_PDF_PAGES", "80")
    monkeypatch.setenv("MAX_DOCUMENTS_PER_SESSION", "5")
    monkeypatch.setenv("MAX_SESSION_STORAGE_MB", "25")
    monkeypatch.setenv("SESSION_TTL_HOURS", "12")
    monkeypatch.setenv("GEMINI_API_KEY", "test-secret-value-123")

    settings = Settings(_env_file=None)

    assert settings.app_env == "production"
    assert settings.allowed_origins_list == [
        "https://docscholar.vercel.app",
        "http://localhost:5173",
    ]
    assert settings.max_file_size_mb == 15
    assert settings.max_pdf_pages == 80
    assert settings.max_documents_per_session == 5
    assert settings.max_session_storage_mb == 25
    assert settings.session_ttl_hours == 12
    assert settings.gemini_api_key is not None
    assert settings.gemini_api_key.get_secret_value() == "test-secret-value-123"
    assert "test-secret-value-123" not in repr(settings)
    assert "test-secret-value-123" not in str(settings)


@pytest.mark.parametrize(
    ("field_name", "bad_value"),
    [
        ("max_file_size_mb", 0),
        ("max_file_size_mb", -5),
        ("max_pdf_pages", 0),
        ("max_documents_per_session", -1),
        ("max_session_storage_mb", 0),
        ("session_ttl_hours", -12),
    ],
)
def test_invalid_numeric_limits_rejected(field_name: str, bad_value: int) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{field_name: bad_value})


def test_wildcard_or_empty_cors_origins_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, allowed_origins="*")

    with pytest.raises(ValidationError):
        Settings(_env_file=None, allowed_origins="   ,  ")


def test_env_file_path_is_absolute_and_cwd_independent(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    expected = DEFAULT_ENV_FILE
    assert expected.is_absolute()
    monkeypatch.chdir(tmp_path)
    assert Settings.model_config["env_file"] == expected
