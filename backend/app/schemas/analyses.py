from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

AnalysisStatus = Literal[
    "queued", "extracting", "prepared", "indexing", "ready", "failed", "cancelled"
]


class CreateAnalysisRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    directory_path: str = Field(min_length=1, max_length=4096)
    recursive: bool = True


class AnalysisResponse(BaseModel):
    id: UUID
    directory_path: str
    recursive: bool
    status: AnalysisStatus
    phase: Literal["discovery", "extraction", "chunking", "embeddings", "persistence", "completed"]
    created_at: datetime
    updated_at: datetime
    pdf_count: int | None
    processed_count: int
    readable_count: int
    page_count: int
    text_page_count: int
    warnings: list[str]
    error: str | None
    chunk_count: int = 0
    embedded_count: int = 0
    embedding_model: str | None = None


class CurrentAnalysisResponse(BaseModel):
    analysis: AnalysisResponse | None


class DocumentResponse(BaseModel):
    id: UUID
    analysis_id: UUID
    file_name: str
    relative_path: str
    status: Literal["pending", "processed", "skipped", "failed"]
    size_bytes: int
    page_count: int
    text_page_count: int
    sha256: str | None
    preview: str | None
    warnings: list[str]


class DocumentListResponse(BaseModel):
    items: list[DocumentResponse]
    total: int
    offset: int
    limit: int


class ExtractedPage(BaseModel):
    document_id: UUID
    page_number: int
    page_label: str
    text: str
