"""Page-level PDF text extraction and usability classification using PyMuPDF.

Extracts raw selectable text independently from every page in 1-based order,
counts non-whitespace characters, detects embedded images (heuristic only, not
definitive scanned-page detection), and classifies each page as usable or
skipped without performing OCR.
"""

from dataclasses import dataclass
from pathlib import Path

import pymupdf

from app.core.security import DocumentError

SKIP_REASON_EMPTY_PAGE = "EMPTY_PAGE"
SKIP_REASON_IMAGE_ONLY_PAGE = "IMAGE_ONLY_PAGE"
SKIP_REASON_INSUFFICIENT_TEXT = "INSUFFICIENT_TEXT"


@dataclass(frozen=True)
class ExtractedPage:
    """Extracted text and usability metadata for a single 1-based PDF page."""

    page_number: int
    extracted_text: str
    character_count: int
    is_usable: bool
    skip_reason: str | None


def normalize_extracted_text(raw_text: str) -> str:
    """Normalize line endings and strip null characters without altering content."""
    return raw_text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")


def count_non_whitespace_chars(text: str) -> int:
    """Return the count of non-whitespace characters in `text`."""
    return sum(1 for ch in text if not ch.isspace())


def classify_page_text(
    text: str,
    *,
    has_images: bool,
    min_chars: int = 30,
) -> tuple[int, bool, str | None]:
    """Classify a single page as usable or skipped based on text density.

    Returns `(character_count, is_usable, skip_reason)`. Pages containing
    images alongside sufficient extractable text remain usable.
    """
    char_count = count_non_whitespace_chars(text)
    if char_count >= min_chars:
        return char_count, True, None
    if char_count == 0 and has_images:
        return 0, False, SKIP_REASON_IMAGE_ONLY_PAGE
    if char_count == 0:
        return 0, False, SKIP_REASON_EMPTY_PAGE
    return char_count, False, SKIP_REASON_INSUFFICIENT_TEXT


def extract_pdf_pages(
    pdf_path: Path,
    *,
    min_page_text_chars: int = 30,
) -> list[ExtractedPage]:
    """Extract and classify text page by page from a validated local PDF file.

    Returns one `ExtractedPage` per PDF page (including skipped/empty pages),
    indexed with 1-based page numbers. Always closes the PyMuPDF document handle.
    """
    doc = None
    try:
        doc = pymupdf.open(str(pdf_path))
        pages: list[ExtractedPage] = []
        for index in range(len(doc)):
            page = doc.load_page(index)
            normalized = normalize_extracted_text(page.get_text("text") or "")
            has_images = bool(page.get_images(full=False))
            char_count, is_usable, skip_reason = classify_page_text(
                normalized,
                has_images=has_images,
                min_chars=min_page_text_chars,
            )
            pages.append(
                ExtractedPage(
                    page_number=index + 1,
                    extracted_text=normalized,
                    character_count=char_count,
                    is_usable=is_usable,
                    skip_reason=skip_reason,
                )
            )
        return pages
    except (pymupdf.FileDataError, RuntimeError, ValueError, OSError) as exc:
        raise DocumentError(
            status_code=500,
            error_code="EXTRACTION_ERROR",
            message="Unable to extract text from the uploaded PDF document.",
        ) from exc
    finally:
        if doc is not None:
            doc.close()
