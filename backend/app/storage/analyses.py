import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

from app.core.errors import AppError
from app.schemas.analyses import (
    AnalysisResponse,
    DocumentListResponse,
    DocumentResponse,
    ExtractedPage,
)


class AnalysisRepository:
    """A single active analysis; replacements purge its documents and extracted text atomically."""

    def __init__(self, database: Path):
        self.database = database

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database, timeout=10)
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def initialize(self) -> None:
        self.database.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.execute("PRAGMA journal_mode = WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS analyses (id TEXT PRIMARY KEY, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS invalidated (id TEXT PRIMARY KEY);
                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY,
                    analysis_id TEXT NOT NULL REFERENCES analyses(id) ON DELETE CASCADE,
                    data TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS pages (
                    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                    page_number INTEGER NOT NULL,
                    page_label TEXT NOT NULL,
                    text TEXT NOT NULL,
                    PRIMARY KEY (document_id, page_number)
                );
                CREATE TABLE IF NOT EXISTS conversations (
                    analysis_id TEXT PRIMARY KEY REFERENCES analyses(id) ON DELETE CASCADE,
                    id TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS chat_requests (
                    analysis_id TEXT NOT NULL REFERENCES analyses(id) ON DELETE CASCADE,
                    conversation_id TEXT NOT NULL,
                    id TEXT NOT NULL,
                    message TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('pending', 'completed', 'failed')),
                    result TEXT,
                    PRIMARY KEY (analysis_id, id)
                );
                CREATE UNIQUE INDEX IF NOT EXISTS one_pending_chat
                    ON chat_requests(analysis_id) WHERE status = 'pending';
                CREATE TABLE IF NOT EXISTS chat_messages (
                    id TEXT PRIMARY KEY,
                    analysis_id TEXT NOT NULL REFERENCES analyses(id) ON DELETE CASCADE,
                    data TEXT NOT NULL
                );
            """)
            for (analysis_id,) in db.execute("SELECT id FROM analyses").fetchall():
                db.execute(
                    "INSERT OR IGNORE INTO conversations VALUES (?, ?)", (analysis_id, str(uuid4()))
                )
            db.execute("UPDATE chat_requests SET status = 'failed' WHERE status = 'pending'")
        current = self.current()
        if current and current.status in ("queued", "extracting"):
            self.update(
                current.id,
                status="failed",
                error="La revisión se interrumpió al cerrar la app. Vuelve a revisar la carpeta.",
            )
        elif current and current.status == "indexing":
            self.update(
                current.id,
                status="prepared",
                phase="completed",
                error="La indexación se interrumpió. Puedes volver a crear el índice.",
            )

    def current(self) -> AnalysisResponse | None:
        with self.connection() as db:
            row = db.execute("SELECT data FROM analyses LIMIT 1").fetchone()
            return AnalysisResponse.model_validate_json(row[0]) if row else None

    @staticmethod
    def _require(db: sqlite3.Connection, analysis_id: UUID) -> AnalysisResponse:
        row = db.execute("SELECT data FROM analyses WHERE id = ?", (str(analysis_id),)).fetchone()
        if row:
            return AnalysisResponse.model_validate_json(row[0])
        old = db.execute("SELECT 1 FROM invalidated WHERE id = ?", (str(analysis_id),)).fetchone()
        if old:
            raise AppError(
                410, "analysis_invalidated", "Esta revisión ha sido sustituida o borrada."
            )
        raise AppError(404, "analysis_not_found", "No se encontró la revisión.")

    def get(self, analysis_id: UUID) -> AnalysisResponse:
        with self.connection() as db:
            return self._require(db, analysis_id)

    def require_current(
        self, db: sqlite3.Connection, analysis_id: UUID, *, ready: bool = False
    ) -> AnalysisResponse:
        analysis = self._require(db, analysis_id)
        if ready and analysis.status != "ready":
            raise AppError(409, "index_not_ready", "Crea el índice antes de hacer preguntas.")
        return analysis

    def is_current(self, analysis_id: UUID) -> bool:
        with self.connection() as db:
            return (
                db.execute("SELECT 1 FROM analyses WHERE id = ?", (str(analysis_id),)).fetchone()
                is not None
            )

    @staticmethod
    def _put(db: sqlite3.Connection, analysis: AnalysisResponse) -> None:
        db.execute(
            "INSERT OR REPLACE INTO analyses(id, data) VALUES (?, ?)",
            (str(analysis.id), analysis.model_dump_json()),
        )

    @staticmethod
    def _update(db: sqlite3.Connection, current: AnalysisResponse, changes: dict) -> None:
        data = current.model_dump() | changes | {"updated_at": datetime.now(UTC)}
        # UPDATE preserves children; replacing a parent row would cascade-delete documents.
        updated = AnalysisResponse.model_validate(data)
        db.execute(
            "UPDATE analyses SET data = ? WHERE id = ?",
            (
                updated.model_dump_json(),
                str(updated.id),
            ),
        )

    def replace(self, analysis: AnalysisResponse) -> None:
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("INSERT OR IGNORE INTO invalidated SELECT id FROM analyses")
            db.execute("DELETE FROM analyses")
            self._put(db, analysis)
            db.execute("INSERT INTO conversations VALUES (?, ?)", (str(analysis.id), str(uuid4())))

    def update(self, analysis_id: UUID, **changes) -> bool:
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                current = self._require(db, analysis_id)
            except AppError:
                return False
            self._update(db, current, changes)
            return True

    def begin_index(self, analysis_id: UUID) -> AnalysisResponse:
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            current = self._require(db, analysis_id)
            if current.status == "ready":
                return current
            if current.status != "prepared":
                raise AppError(409, "analysis_not_prepared", "Espera a que termine la revisión.")
            self._update(
                db,
                current,
                {
                    "status": "indexing",
                    "phase": "chunking",
                    "error": None,
                    "chunk_count": 0,
                    "embedded_count": 0,
                    "embedding_model": None,
                },
            )
            return self._require(db, analysis_id)

    def demote_index(self, analysis_id: UUID, error: str) -> None:
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                current = self._require(db, analysis_id)
            except AppError:
                return
            if current.status == "ready":
                self._update(
                    db, current, {"status": "prepared", "phase": "completed", "error": error}
                )

    def publish_index(self, analysis_id: UUID, publish: Callable[[], None], model: str) -> bool:
        # Filesystem publication and ready status are guarded against a concurrent replacement.
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                current = self._require(db, analysis_id)
            except AppError:
                return False
            if current.status != "indexing":
                return False
            publish()
            self._update(
                db,
                current,
                {
                    "status": "ready",
                    "phase": "completed",
                    "error": None,
                    "embedding_model": model,
                },
            )
            return True

    def discover(
        self, analysis_id: UUID, documents: list[DocumentResponse], warnings: list[str]
    ) -> bool:
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                current = self._require(db, analysis_id)
            except AppError:
                return False
            db.executemany(
                "INSERT INTO documents(id, analysis_id, data) VALUES (?, ?, ?)",
                [(str(doc.id), str(analysis_id), doc.model_dump_json()) for doc in documents],
            )
            self._update(
                db,
                current,
                {
                    "status": "extracting",
                    "phase": "extraction",
                    "pdf_count": len(documents),
                    "warnings": warnings,
                },
            )
            return True

    def complete_document(self, document: DocumentResponse, pages: list[ExtractedPage]) -> bool:
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                current = self._require(db, document.analysis_id)
            except AppError:
                return False
            db.execute(
                "UPDATE documents SET data = ? WHERE id = ?",
                (
                    document.model_dump_json(),
                    str(document.id),
                ),
            )
            db.executemany(
                "INSERT INTO pages VALUES (?, ?, ?, ?)",
                [
                    (str(document.id), page.page_number, page.page_label, page.text)
                    for page in pages
                ],
            )
            self._update(
                db,
                current,
                {
                    "processed_count": current.processed_count + 1,
                    "readable_count": current.readable_count + (document.status == "processed"),
                    "page_count": current.page_count + document.page_count,
                    "text_page_count": current.text_page_count + len(pages),
                    "warnings": current.warnings
                    + [f"{document.relative_path}: {warning}" for warning in document.warnings],
                },
            )
            return True

    def documents(self, analysis_id: UUID, offset: int, limit: int) -> DocumentListResponse:
        with self.connection() as db:
            db.execute("BEGIN")
            self._require(db, analysis_id)
            total = db.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
            rows = db.execute(
                "SELECT data FROM documents ORDER BY rowid LIMIT ? OFFSET ?",
                (
                    limit,
                    offset,
                ),
            ).fetchall()
            return DocumentListResponse(
                items=[DocumentResponse.model_validate_json(row[0]) for row in rows],
                total=total,
                offset=offset,
                limit=limit,
            )

    def pages(self, analysis_id: UUID) -> list[ExtractedPage]:
        with self.connection() as db:
            db.execute("BEGIN")
            self._require(db, analysis_id)
            rows = db.execute(
                "SELECT document_id, page_number, page_label, text FROM pages "
                "ORDER BY document_id, page_number"
            ).fetchall()
            return [
                ExtractedPage(document_id=r[0], page_number=r[1], page_label=r[2], text=r[3])
                for r in rows
            ]

    def delete(self, analysis_id: UUID) -> None:
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            self._require(db, analysis_id)
            db.execute("INSERT OR IGNORE INTO invalidated VALUES (?)", (str(analysis_id),))
            db.execute("DELETE FROM analyses WHERE id = ?", (str(analysis_id),))
