"""Upload security helpers: filename sanitization, PDF validation, and domain errors."""

import re
from pathlib import PurePosixPath

PDF_MAGIC_BYTES = b"%PDF-"
UPLOAD_CHUNK_SIZE = 64 * 1024  # 64 KB bounded streaming chunks
MAX_FILENAME_LENGTH = 150

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
_UNSAFE_CHARS_RE = re.compile(r"[^A-Za-z0-9._() -]")
_WHITESPACE_RE = re.compile(r"\s+")


class DocumentError(Exception):
    """Controlled application error with HTTP status and machine-readable code."""

    def __init__(self, status_code: int, error_code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.message = message


def sanitize_filename(raw_filename: str | None) -> str:
    """Strip directory paths, control characters, and unsafe symbols from a filename."""
    if not raw_filename:
        return "document.pdf"

    # Normalize Windows backslashes so PurePosixPath strips both POSIX and Windows paths.
    normalized = raw_filename.replace("\\", "/")
    cleaned = _CONTROL_CHARS_RE.sub("", normalized)
    base_name = PurePosixPath(cleaned).name

    # Remove unsafe punctuation and collapse spaces.
    base_name = _UNSAFE_CHARS_RE.sub("_", base_name)
    base_name = _WHITESPACE_RE.sub(" ", base_name).strip(" .")

    if not base_name or base_name.lower() == ".pdf":
        return "document.pdf"

    if len(base_name) > MAX_FILENAME_LENGTH:
        suffix = ".pdf" if base_name.lower().endswith(".pdf") else ""
        stem_limit = MAX_FILENAME_LENGTH - len(suffix)
        base_name = f"{base_name[:stem_limit].rstrip(' ._')}{suffix}"

    return base_name


def has_pdf_extension(filename: str | None) -> bool:
    """Return True only when the sanitized basename ends with `.pdf`."""
    if not filename:
        return False
    # Check extension on the raw basename after removing control chars so `a.pdf\x00.txt` fails.
    normalized = _CONTROL_CHARS_RE.sub("", filename.replace("\\", "/")).strip()
    return PurePosixPath(normalized).name.lower().endswith(".pdf")


def has_pdf_magic_bytes(header: bytes) -> bool:
    """Verify the actual PDF file signature rather than trusting client MIME types."""
    return header.startswith(PDF_MAGIC_BYTES)
