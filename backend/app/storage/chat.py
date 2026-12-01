import sqlite3
from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.core.errors import AppError
from app.schemas.chat import (
    ChatMessageResponse,
    ChatRequest,
    ChatResponse,
    MessageListResponse,
)
from app.schemas.search import SearchSource
from app.storage.analyses import AnalysisRepository


class ChatRepository:
    def __init__(self, analyses: AnalysisRepository):
        self.analyses = analyses

    def _conversation(self, db: sqlite3.Connection, analysis_id: UUID) -> UUID:
        self.analyses.require_current(db, analysis_id)
        row = db.execute(
            "SELECT id FROM conversations WHERE analysis_id = ?", (str(analysis_id),)
        ).fetchone()
        return UUID(row[0])

    def _check(self, db: sqlite3.Connection, analysis_id: UUID, conversation_id: UUID) -> None:
        if self._conversation(db, analysis_id) != conversation_id:
            raise AppError(
                409, "conversation_reset", "La conversación ha cambiado. Actualiza el chat."
            )

    def check_request(self, analysis_id: UUID, request: ChatRequest) -> None:
        with self.analyses.connection() as db:
            db.execute("BEGIN")
            self.analyses.require_current(db, analysis_id, ready=True)
            self._check(db, analysis_id, request.conversation_id)
            row = db.execute(
                "SELECT status FROM chat_requests WHERE analysis_id = ? AND id = ?",
                (str(analysis_id), str(request.client_message_id)),
            ).fetchone()
            if not row or row[0] != "pending":
                raise AppError(409, "request_not_pending", "La pregunta ya no está en curso.")

    def claim(self, analysis_id: UUID, request: ChatRequest) -> ChatResponse | None:
        with self.analyses.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            self.analyses.require_current(db, analysis_id, ready=True)
            self._check(db, analysis_id, request.conversation_id)
            row = db.execute(
                "SELECT message, status, result FROM chat_requests "
                "WHERE analysis_id = ? AND id = ?",
                (str(analysis_id), str(request.client_message_id)),
            ).fetchone()
            if row and row[0] != request.message:
                raise AppError(
                    409, "message_id_conflict", "Ese identificador pertenece a otra pregunta."
                )
            if row and row[1] == "completed":
                return ChatResponse.model_validate_json(row[2])
            if db.execute(
                "SELECT 1 FROM chat_requests WHERE analysis_id = ? AND status = 'pending'",
                (str(analysis_id),),
            ).fetchone():
                raise AppError(
                    409,
                    "chat_busy",
                    "Hay una respuesta en curso. Espera antes de enviar otra pregunta.",
                )
            db.execute(
                "INSERT OR REPLACE INTO chat_requests VALUES (?, ?, ?, ?, 'pending', NULL)",
                (
                    str(analysis_id),
                    str(request.conversation_id),
                    str(request.client_message_id),
                    request.message,
                ),
            )
            return None

    def fail(self, analysis_id: UUID, request: ChatRequest) -> None:
        with self.analyses.connection() as db:
            db.execute(
                "UPDATE chat_requests SET status = 'failed' WHERE analysis_id = ? "
                "AND conversation_id = ? AND id = ? AND status = 'pending'",
                (
                    str(analysis_id),
                    str(request.conversation_id),
                    str(request.client_message_id),
                ),
            )

    def finish(
        self, analysis_id: UUID, request: ChatRequest, answer: str, sources: list[SearchSource]
    ) -> ChatResponse:
        with self.analyses.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            self.analyses.require_current(db, analysis_id, ready=True)
            self._check(db, analysis_id, request.conversation_id)
            row = db.execute(
                "SELECT status FROM chat_requests WHERE analysis_id = ? AND id = ?",
                (str(analysis_id), str(request.client_message_id)),
            ).fetchone()
            if not row or row[0] != "pending":
                raise AppError(409, "request_not_pending", "La pregunta ya no está en curso.")
            now = datetime.now(UTC)
            user = ChatMessageResponse(
                id=uuid4(), role="user", content=request.message, sources=[], created_at=now
            )
            assistant = ChatMessageResponse(
                id=uuid4(), role="assistant", content=answer, sources=sources, created_at=now
            )
            result = ChatResponse(
                analysis_id=analysis_id,
                conversation_id=request.conversation_id,
                client_message_id=request.client_message_id,
                user_message=user,
                assistant_message=assistant,
            )
            db.executemany(
                "INSERT INTO chat_messages VALUES (?, ?, ?)",
                [
                    (str(message.id), str(analysis_id), message.model_dump_json())
                    for message in (user, assistant)
                ],
            )
            db.execute(
                "UPDATE chat_requests SET status = 'completed', result = ? "
                "WHERE analysis_id = ? AND id = ?",
                (
                    result.model_dump_json(),
                    str(analysis_id),
                    str(request.client_message_id),
                ),
            )
            return result

    def messages(self, analysis_id: UUID, offset: int = 0, limit: int = 100) -> MessageListResponse:
        with self.analyses.connection() as db:
            db.execute("BEGIN")
            conversation_id = self._conversation(db, analysis_id)
            total = db.execute(
                "SELECT COUNT(*) FROM chat_messages WHERE analysis_id = ?", (str(analysis_id),)
            ).fetchone()[0]
            rows = db.execute(
                "SELECT data FROM chat_messages WHERE analysis_id = ? "
                "ORDER BY rowid DESC LIMIT ? OFFSET ?",
                (str(analysis_id), limit, offset),
            ).fetchall()
            return MessageListResponse(
                analysis_id=analysis_id,
                conversation_id=conversation_id,
                items=[ChatMessageResponse.model_validate_json(row[0]) for row in reversed(rows)],
                total=total,
                offset=offset,
                limit=limit,
            )

    def reset(self, analysis_id: UUID, conversation_id: UUID) -> MessageListResponse:
        with self.analyses.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            self._check(db, analysis_id, conversation_id)
            db.execute("DELETE FROM chat_messages WHERE analysis_id = ?", (str(analysis_id),))
            db.execute("DELETE FROM chat_requests WHERE analysis_id = ?", (str(analysis_id),))
            new_id = uuid4()
            db.execute(
                "UPDATE conversations SET id = ? WHERE analysis_id = ?",
                (str(new_id), str(analysis_id)),
            )
            return MessageListResponse(
                analysis_id=analysis_id,
                conversation_id=new_id,
                items=[],
                total=0,
                offset=0,
                limit=100,
            )
