"""Pydantic response schemas for document upload endpoints."""

from pydantic import BaseModel


class DocumentUploadResponse(BaseModel):
    """Public metadata returned after a PDF passes validation and extraction."""

    document_id: str
    original_name: str
    file_size_bytes: int
    page_count: int
    usable_pages: int
    skipped_pages: int
    skipped_page_numbers: list[int]
    warning: str | None = None
    status: str
    uploaded_at: str
    expires_at: str


class DocumentListItem(BaseModel):
    document_id: str
    original_name: str
    file_size_bytes: int
    page_count: int
    indexed_pages: int
    skipped_pages: list[int]
    status: str
    uploaded_at: str
    expires_at: str
