from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=10)


class SearchSource(BaseModel):
    id: str
    document_id: UUID
    file_name: str
    relative_path: str
    page_number: int = Field(ge=1)
    page_label: str
    excerpt: str
    similarity: float | None


class SearchResponse(BaseModel):
    analysis_id: UUID
    sources: list[SearchSource]
