from uuid import UUID

from fastapi import APIRouter, Query, Request

from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    MessageListResponse,
    ResetConversationRequest,
)
from app.schemas.errors import ErrorResponse

router = APIRouter(
    tags=["Chat"],
    responses={
        status: {"model": ErrorResponse} for status in (404, 409, 410, 429, 500, 502, 503, 504)
    },
)


@router.get(
    "/analyses/{analysis_id}/messages",
    response_model=MessageListResponse,
    operation_id="get_messages",
)
def get_messages(
    request: Request,
    analysis_id: UUID,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
) -> MessageListResponse:
    """Offset counts from the newest message; each returned page is chronological."""
    return request.app.state.chat_repository.messages(analysis_id, offset, limit)


@router.post(
    "/analyses/{analysis_id}/messages", response_model=ChatResponse, operation_id="send_message"
)
def send_message(request: Request, analysis_id: UUID, body: ChatRequest) -> ChatResponse:
    """Generate and atomically save a turn. Retry the same UUID to recover a completed result."""
    return request.app.state.chat.answer(analysis_id, body)


@router.delete(
    "/analyses/{analysis_id}/messages",
    response_model=MessageListResponse,
    operation_id="reset_conversation",
)
def reset_conversation(
    request: Request, analysis_id: UUID, body: ResetConversationRequest
) -> MessageListResponse:
    """Forget history and invalidate pending answers while preserving the vector index."""
    return request.app.state.chat_repository.reset(analysis_id, body.conversation_id)
