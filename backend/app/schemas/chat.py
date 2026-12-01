from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.search import SearchSource


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    message: str = Field(min_length=1, max_length=2000)
    client_message_id: UUID
    conversation_id: UUID


class ChatMessageResponse(BaseModel):
    id: UUID
    role: Literal["user", "assistant"]
    content: str
    sources: list[SearchSource]
    created_at: datetime


class ChatResponse(BaseModel):
    analysis_id: UUID
    conversation_id: UUID
    client_message_id: UUID
    user_message: ChatMessageResponse
    assistant_message: ChatMessageResponse


class MessageListResponse(BaseModel):
    analysis_id: UUID
    conversation_id: UUID
    items: list[ChatMessageResponse]
    total: int
    offset: int
    limit: int


class ResetConversationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    conversation_id: UUID


class AnswerDraft(BaseModel):
    """Internal structured output; source identifiers are validated before any message is saved."""

    model_config = ConfigDict(extra="forbid")
    answer: str = Field(min_length=1, max_length=12000)
    citations: list[str] = Field(max_length=10)
    grounded: bool
