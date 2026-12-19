"""Local temporary PDF storage and SQLite document/page metadata manager.

Uses only Python's standard library (`sqlite3`, `pathlib`, `threading`).
Internal storage paths and session tokens stay private and are never returned
by public API responses.
"""

import logging
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence
from uuid import UUID

from app.core.security import DocumentError
from app.core.session import hash_session_token

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DocumentRecord:
    """Internal representation of an uploaded document row."""

    document_id: str
    session_token: str
    original_name: str
    storage_path: str
    file_size_bytes: int
    page_count: int
    status: str
    created_at: str
    expires_at: str


@dataclass(frozen=True)
class PageRecord:
    """Internal representation of an extracted PDF page row."""

    document_id: str
    page_number: int
    extracted_text: str
    character_count: int = 0
    is_usable: bool = True
    skip_reason: str | None = None


def _is_expired(expires_at_iso: str, now_utc: datetime) -> bool:
    expires_dt = datetime.fromisoformat(expires_at_iso)
    if expires_dt.tzinfo is None:
        expires_dt = expires_dt.replace(tzinfo=timezone.utc)
    return expires_dt <= now_utc


class DocumentStorage:
    """Manages filesystem upload targets and transactional SQLite metadata."""

    def __init__(self, upload_dir: Path, database_path: Path) -> None:
        self.upload_dir = upload_dir.resolve()
        self.database_path = database_path.resolve()
        self._lock = threading.Lock()
        self._initialized = False

    def initialize(self) -> None:
        """Create required directories, tables, and safe idempotent migrations."""
        if self._initialized:
            return
        with self._lock:
            if self._initialized:
                return
            self.upload_dir.mkdir(parents=True, exist_ok=True)
            self.database_path.parent.mkdir(parents=True, exist_ok=True)
            conn = self._connect()
            try:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS documents (
                        document_id TEXT PRIMARY KEY,
                        session_token TEXT NOT NULL,
                        original_name TEXT NOT NULL,
                        storage_path TEXT NOT NULL,
                        file_size_bytes INTEGER NOT NULL,
                        page_count INTEGER NOT NULL,
                        status TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        expires_at TEXT NOT NULL
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE INDEX IF NOT EXISTS idx_documents_session_token
                    ON documents (session_token)
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS document_pages (
                        document_id TEXT NOT NULL,
                        page_number INTEGER NOT NULL,
                        extracted_text TEXT NOT NULL,
                        character_count INTEGER NOT NULL DEFAULT 0,
                        is_usable INTEGER NOT NULL DEFAULT 1,
                        skip_reason TEXT,
                        PRIMARY KEY (document_id, page_number),
                        FOREIGN KEY (document_id)
                            REFERENCES documents (document_id)
                            ON DELETE CASCADE
                    )
                    """
                )
                self._migrate_document_pages_columns(conn)
                self._migrate_raw_session_tokens(conn)
                conn.commit()
            finally:
                conn.close()
            self._initialized = True

    @staticmethod
    def _migrate_document_pages_columns(conn: sqlite3.Connection) -> None:
        """Add Step 2.6 page-classification columns safely to older databases."""
        existing = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(document_pages)").fetchall()
        }
        migrations = [
            (
                "character_count",
                "ALTER TABLE document_pages ADD COLUMN character_count INTEGER NOT NULL DEFAULT 0",
            ),
            (
                "is_usable",
                "ALTER TABLE document_pages ADD COLUMN is_usable INTEGER NOT NULL DEFAULT 1",
            ),
            (
                "skip_reason",
                "ALTER TABLE document_pages ADD COLUMN skip_reason TEXT",
            ),
        ]
        for col_name, ddl in migrations:
            if col_name not in existing:
                conn.execute(ddl)

    @staticmethod
    def _migrate_raw_session_tokens(conn: sqlite3.Connection) -> None:
        """Hash any legacy raw UUID session tokens in `documents` using SHA-256."""
        rows = conn.execute(
            "SELECT document_id, session_token FROM documents"
        ).fetchall()
        for row in rows:
            token = str(row["session_token"])
            if len(token) == 64 and all(ch in "0123456789abcdef" for ch in token):
                continue
            try:
                normalized = str(UUID(token))
            except ValueError:
                normalized = token
            conn.execute(
                "UPDATE documents SET session_token = ? WHERE document_id = ?",
                (hash_session_token(normalized), row["document_id"]),
            )

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(
            self.database_path,
            timeout=15.0,
            isolation_level=None,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _require_owned_active_document(
        self,
        conn: sqlite3.Connection,
        document_id: str,
        session_token: str,
    ) -> sqlite3.Row:
        """Ensure document exists, belongs to `session_token`, and is not expired."""
        owner_hash = hash_session_token(session_token)
        row = conn.execute(
            """
            SELECT * FROM documents
            WHERE document_id = ? AND session_token = ?
            """,
            (document_id, owner_hash),
        ).fetchone()
        if row is None:
            raise DocumentError(
                status_code=404,
                error_code="DOCUMENT_NOT_FOUND",
                message="Document not found for the active session.",
            )
        if _is_expired(row["expires_at"], datetime.now(timezone.utc)):
            raise DocumentError(
                status_code=410,
                error_code="DOCUMENT_EXPIRED",
                message="This document has expired. Please re-upload it.",
            )
        return row

    def build_safe_storage_path(self, document_id: str) -> Path:
        """Return an absolute PDF path strictly inside `self.upload_dir`."""
        candidate = (self.upload_dir / f"{document_id}.pdf").resolve()
        if candidate.parent != self.upload_dir:
            raise ValueError("Resolved storage path escapes the upload directory.")
        return candidate

    def register_document(
        self,
        record: DocumentRecord,
        *,
        max_documents_per_session: int,
        max_session_storage_bytes: int,
    ) -> tuple[bool, str | None]:
        """Atomically verify per-session quotas and insert a document metadata row.

        Failed uploads (`status = 'failed'`) whose files were deleted do not
        consume active session document slots or storage quotas.
        """
        self.initialize()
        owner_hash = hash_session_token(record.session_token)
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute(
                    """
                    SELECT
                        COUNT(*) AS doc_count,
                        COALESCE(SUM(file_size_bytes), 0) AS total_bytes
                    FROM documents
                    WHERE session_token = ?
                      AND status != 'failed'
                      AND expires_at > ?
                    """,
                    (owner_hash, now_iso),
                ).fetchone()

                doc_count = int(row["doc_count"])
                total_bytes = int(row["total_bytes"])

                if doc_count >= max_documents_per_session:
                    conn.execute("ROLLBACK")
                    return False, "SESSION_DOCUMENT_LIMIT_EXCEEDED"

                if total_bytes + record.file_size_bytes > max_session_storage_bytes:
                    conn.execute("ROLLBACK")
                    return False, "SESSION_STORAGE_LIMIT_EXCEEDED"

                conn.execute(
                    """
                    INSERT INTO documents (
                        document_id,
                        session_token,
                        original_name,
                        storage_path,
                        file_size_bytes,
                        page_count,
                        status,
                        created_at,
                        expires_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        record.document_id,
                        owner_hash,
                        record.original_name,
                        record.storage_path,
                        record.file_size_bytes,
                        record.page_count,
                        record.status,
                        record.created_at,
                        record.expires_at,
                    ),
                )
                conn.execute("COMMIT")
                return True, None
            except Exception:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
            finally:
                conn.close()

    def update_document_status(
        self,
        document_id: str,
        session_token: str,
        new_status: str,
    ) -> None:
        """Update lifecycle status for an owned, non-expired document."""
        self.initialize()
        owner_hash = hash_session_token(session_token)
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                self._require_owned_active_document(conn, document_id, session_token)
                conn.execute(
                    """
                    UPDATE documents
                    SET status = ?
                    WHERE document_id = ? AND session_token = ?
                    """,
                    (new_status, document_id, owner_hash),
                )
                conn.execute("COMMIT")
            except Exception:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
            finally:
                conn.close()

    def save_extracted_pages(
        self,
        document_id: str,
        session_token: str,
        pages: Sequence[tuple[int, str] | tuple[int, str, int, bool, str | None]],
        *,
        new_status: str = "extracted",
    ) -> None:
        """Atomically replace all extracted page rows for an owned active document.

        Accepts either `(page_number, extracted_text)` tuples (backward
        compatible) or full `(page_number, extracted_text, character_count,
        is_usable, skip_reason)` tuples.
        """
        normalized_rows = []
        for entry in pages:
            if len(entry) == 2:
                page_num, text = entry
                char_count = sum(1 for ch in text if not ch.isspace())
                normalized_rows.append((document_id, page_num, text, char_count, 1, None))
            else:
                page_num, text, char_count, is_usable, skip_reason = entry
                normalized_rows.append(
                    (document_id, page_num, text, int(char_count), int(bool(is_usable)), skip_reason)
                )

        self.initialize()
        owner_hash = hash_session_token(session_token)
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                self._require_owned_active_document(conn, document_id, session_token)
                conn.execute(
                    "DELETE FROM document_pages WHERE document_id = ?",
                    (document_id,),
                )
                conn.executemany(
                    """
                    INSERT INTO document_pages (
                        document_id,
                        page_number,
                        extracted_text,
                        character_count,
                        is_usable,
                        skip_reason
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    normalized_rows,
                )
                conn.execute(
                    """
                    UPDATE documents
                    SET status = ?
                    WHERE document_id = ? AND session_token = ?
                    """,
                    (new_status, document_id, owner_hash),
                )
                conn.execute("COMMIT")
            except Exception:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
            finally:
                conn.close()

    def mark_extraction_failed(
        self,
        document_id: str,
        session_token: str,
    ) -> None:
        """Clear any page records and mark an owned document as failed."""
        self.initialize()
        owner_hash = hash_session_token(session_token)
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    "DELETE FROM document_pages WHERE document_id = ?",
                    (document_id,),
                )
                conn.execute(
                    """
                    UPDATE documents
                    SET status = 'failed'
                    WHERE document_id = ? AND session_token = ?
                    """,
                    (document_id, owner_hash),
                )
                conn.execute("COMMIT")
            except Exception:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
            finally:
                conn.close()

    def delete_document_and_pages(
        self,
        document_id: str,
        session_token: str,
    ) -> None:
        """Delete a rejected document row and cascade-delete its page rows."""
        self.initialize()
        owner_hash = hash_session_token(session_token)
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    "DELETE FROM documents WHERE document_id = ? AND session_token = ?",
                    (document_id, owner_hash),
                )
                conn.execute("COMMIT")
            except Exception:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
            finally:
                conn.close()

    def list_documents(self, session_token: str) -> list[dict]:
        """List only active documents owned by the session, with page counts."""
        self.initialize()
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    """SELECT d.document_id, d.original_name, d.file_size_bytes,
                              d.page_count, d.status, d.created_at, d.expires_at,
                              COALESCE(SUM(CASE WHEN p.is_usable = 1 THEN 1 ELSE 0 END), 0) AS usable_pages,
                              GROUP_CONCAT(CASE WHEN p.is_usable = 0 THEN p.page_number END) AS skipped_page_numbers
                       FROM documents d LEFT JOIN document_pages p ON p.document_id = d.document_id
                       WHERE d.session_token = ? AND d.status != 'failed' AND d.expires_at > ?
                       GROUP BY d.document_id ORDER BY d.created_at DESC""",
                    (hash_session_token(session_token), datetime.now(timezone.utc).isoformat()),
                ).fetchall()
                return [dict(row) for row in rows]
            finally:
                conn.close()

    def delete_owned_document(self, document_id: str, session_token: str) -> None:
        """Delete an owned active document and its PDF without trusting a stored path."""
        self.initialize()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                row = self._require_owned_active_document(conn, document_id, session_token)
                if row["status"] == "extracting":
                    raise DocumentError(409, "DOCUMENT_BUSY", "Document extraction is still in progress.")
                conn.execute("DELETE FROM documents WHERE document_id = ? AND session_token = ?",
                             (document_id, hash_session_token(session_token)))
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
            finally:
                conn.close()
        try:
            self.build_safe_storage_path(document_id).unlink(missing_ok=True)
        except OSError:
            logger.warning("Failed to remove deleted PDF file.")

    def cleanup_expired_documents(self, now_utc: datetime | None = None) -> int:
        """Remove expired document rows, cascaded page rows, and stored PDF files.

        Skips documents currently in `status = 'extracting'` to avoid interfering
        with in-flight uploads. Handles missing files and unlink errors safely.
        """
        self.initialize()
        current_utc = now_utc or datetime.now(timezone.utc)
        now_iso = current_utc.isoformat()
        paths_to_remove: list[Path] = []
        removed_count = 0

        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                rows = conn.execute(
                    """
                    SELECT document_id, storage_path
                    FROM documents
                    WHERE expires_at <= ? AND status != 'extracting'
                    """,
                    (now_iso,),
                ).fetchall()
                if rows:
                    doc_ids = [(row["document_id"],) for row in rows]
                    paths_to_remove = [Path(row["storage_path"]) for row in rows]
                    conn.executemany(
                        "DELETE FROM documents WHERE document_id = ?",
                        doc_ids,
                    )
                    removed_count = len(rows)
                conn.execute("COMMIT")
            except Exception:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
            finally:
                conn.close()

        for file_path in paths_to_remove:
            try:
                file_path.unlink(missing_ok=True)
            except OSError:
                logger.warning("Failed to remove expired PDF file during cleanup.")

        return removed_count

    def recover_interrupted_extractions(self) -> int:
        """Mark stale `status = 'extracting'` documents as failed on startup.

        Intended for the single-worker MVP architecture where no extraction can
        be genuinely in-flight before the server starts accepting requests.
        """
        self.initialize()
        paths_to_remove: list[Path] = []
        recovered_count = 0

        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                rows = conn.execute(
                    """
                    SELECT document_id, storage_path
                    FROM documents
                    WHERE status = 'extracting'
                    """
                ).fetchall()
                if rows:
                    doc_ids = [(row["document_id"],) for row in rows]
                    paths_to_remove = [Path(row["storage_path"]) for row in rows]
                    conn.executemany(
                        "DELETE FROM document_pages WHERE document_id = ?",
                        doc_ids,
                    )
                    conn.executemany(
                        "UPDATE documents SET status = 'failed' WHERE document_id = ?",
                        doc_ids,
                    )
                    recovered_count = len(rows)
                conn.execute("COMMIT")
            except Exception:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
            finally:
                conn.close()

        for file_path in paths_to_remove:
            try:
                file_path.unlink(missing_ok=True)
            except OSError:
                logger.warning("Failed to remove interrupted upload PDF during recovery.")

        return recovered_count

    def get_document_pages(
        self,
        document_id: str,
        session_token: str,
    ) -> list[PageRecord]:
        """Return ordered extracted pages for an owned, non-expired document."""
        self.initialize()
        with self._lock:
            conn = self._connect()
            try:
                self._require_owned_active_document(conn, document_id, session_token)
                rows = conn.execute(
                    """
                    SELECT
                        document_id,
                        page_number,
                        extracted_text,
                        character_count,
                        is_usable,
                        skip_reason
                    FROM document_pages
                    WHERE document_id = ?
                    ORDER BY page_number ASC
                    """,
                    (document_id,),
                ).fetchall()
                return [
                    PageRecord(
                        document_id=str(row["document_id"]),
                        page_number=int(row["page_number"]),
                        extracted_text=str(row["extracted_text"]),
                        character_count=int(row["character_count"]),
                        is_usable=bool(row["is_usable"]),
                        skip_reason=row["skip_reason"],
                    )
                    for row in rows
                ]
            finally:
                conn.close()
