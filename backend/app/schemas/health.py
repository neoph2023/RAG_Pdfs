from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    app: Literal["RAG sobre PDFs"] = "RAG sobre PDFs"
    version: str = "0.1.0"
    openai_configured: bool
    analysis_available: Literal[True] = True
    chat_available: Literal[False] = False
