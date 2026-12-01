import os
from pathlib import Path

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / "backend" / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    openai_api_key: SecretStr = SecretStr("")
    openai_chat_model: str = "gpt-4.1-mini"
    openai_embedding_model: str = "text-embedding-3-small"
    data_dir: Path = PROJECT_ROOT / "data"
    document_roots: list[Path] = Field(default_factory=list)
    max_pdfs: int = Field(default=100, ge=1, le=10000)
    max_pdf_bytes: int = Field(default=50 * 1024 * 1024, ge=1)
    max_pages: int = Field(default=2000, ge=1)
    max_scan_entries: int = Field(default=50000, ge=1)
    chunk_size: int = Field(default=800, ge=64, le=4000)
    chunk_overlap: int = Field(default=120, ge=0)
    max_chunks: int = Field(default=10000, ge=1, le=50000)
    embedding_dimensions: int = Field(default=1536, ge=8, le=3072)
    embedding_batch_size: int = Field(default=16, ge=1, le=128)
    openai_timeout: float = Field(default=30, ge=1, le=120)
    chat_history_tokens: int = Field(default=3000, ge=64, le=12000)
    chat_context_tokens: int = Field(default=6000, ge=128, le=20000)
    chat_question_tokens: int = Field(default=1000, ge=32, le=2000)
    chat_max_tokens: int = Field(default=1200, ge=128, le=4000)
    chat_top_k: int = Field(default=5, ge=1, le=10)

    @model_validator(mode="after")
    def validate_chunking(self):
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("CHUNK_OVERLAP debe ser menor que CHUNK_SIZE")
        return self

    @field_validator("data_dir", mode="before")
    @classmethod
    def resolve_data_dir(cls, value: str | Path) -> Path:
        path = Path(value).expanduser()
        resolved = (PROJECT_ROOT / path).resolve() if not path.is_absolute() else path.resolve()
        if not resolved.is_relative_to(PROJECT_ROOT) or resolved == PROJECT_ROOT:
            raise ValueError("DATA_DIR debe ser una subcarpeta del proyecto")
        return resolved

    @property
    def openai_configured(self) -> bool:
        return bool(self.openai_api_key.get_secret_value().strip())

    def prepare_directories(self) -> None:
        for directory in ("indexes", "tmp", "models", "cache/models", "cache/tokenizers"):
            (self.data_dir / directory).mkdir(parents=True, exist_ok=True)
        # Set before any model/tokenizer library is initialized.
        os.environ["HF_HOME"] = str(self.data_dir / "cache" / "models")
        os.environ["TIKTOKEN_CACHE_DIR"] = str(self.data_dir / "cache" / "tokenizers")
