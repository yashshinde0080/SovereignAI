"""SQLite persistence for uploaded chat files."""

import sqlite3
from contextlib import closing
from pathlib import Path

from app.config import settings

_SCHEMA = """
CREATE TABLE IF NOT EXISTS files (
    file_id TEXT PRIMARY KEY,
    filename TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    kind TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    chars INTEGER NOT NULL DEFAULT 0,
    preview TEXT NOT NULL DEFAULT '',
    inline_text TEXT,
    rag_document_id TEXT,
    mode TEXT NOT NULL DEFAULT 'inline',
    method TEXT NOT NULL DEFAULT 'text',
    warning TEXT,
    path TEXT,
    content_hash TEXT,
    created_at TEXT DEFAULT (datetime('now'))
)
"""

_COLUMNS = (
    "file_id", "filename", "mime_type", "kind", "size_bytes", "chars",
    "preview", "inline_text", "rag_document_id", "mode", "method",
    "warning", "path", "content_hash",
)


class FileStore:
    """File metadata/extracted-text store in sovereign.db (table: files)."""

    def __init__(self, db_path: str | Path | None = None, uploads_dir: str | Path | None = None):
        self.db_path = str(db_path or settings.database_path)
        self.uploads_dir = Path(uploads_dir) if uploads_dir else (settings.workspace_dir / "uploads")
        self.uploads_dir.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    def _ensure_schema(self) -> None:
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as conn:
            conn.execute(_SCHEMA)
            columns = {row[1] for row in conn.execute("PRAGMA table_info(files)")}
            if "content_hash" not in columns:
                conn.execute("ALTER TABLE files ADD COLUMN content_hash TEXT")
            conn.commit()

    def save(self, record: dict) -> None:
        placeholders = ", ".join("?" for _ in _COLUMNS)
        values = tuple(record.get(col) for col in _COLUMNS)
        with closing(self._connect()) as conn:
            conn.execute(
                f"INSERT OR REPLACE INTO files ({', '.join(_COLUMNS)}) VALUES ({placeholders})",
                values,
            )
            conn.commit()

    def get(self, file_id: str) -> dict | None:
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT * FROM files WHERE file_id = ?", (file_id,)).fetchone()
        return dict(row) if row is not None else None

    def find_by_hash(self, content_hash: str) -> dict | None:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM files WHERE content_hash = ? ORDER BY created_at LIMIT 1",
                (content_hash,),
            ).fetchone()
        return dict(row) if row is not None else None
