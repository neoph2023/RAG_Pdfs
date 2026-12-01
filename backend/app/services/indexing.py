import hashlib
import json
import math
import time
from collections.abc import Callable
from importlib.metadata import version
from uuid import UUID

from app.core.config import Settings
from app.core.errors import AppError
from app.schemas.search import SearchRequest, SearchResponse, SearchSource
from app.services.discovery import Superseded
from app.storage.analyses import AnalysisRepository
from app.storage.indexes import IndexStorage


def provider_error(error: Exception) -> AppError:
    from openai import (
        APIConnectionError,
        APIStatusError,
        APITimeoutError,
        AuthenticationError,
        RateLimitError,
    )

    if isinstance(error, AuthenticationError):
        return AppError(
            503,
            "openai_authentication",
            "OpenAI no acepta la clave configurada. Revisa backend/.env.",
        )
    if isinstance(error, RateLimitError):
        if (
            getattr(error, "code", None) in ("credit_balance_exhausted", "insufficient_quota")
            or getattr(error, "type", None) == "insufficient_quota"
        ):
            return AppError(
                429,
                "openai_quota_exhausted",
                "OpenAI indica que el saldo de la API está agotado. "
                "Revisa la facturación de tu cuenta o proyecto antes de reintentar.",
            )
        return AppError(
            429,
            "openai_rate_limit",
            "OpenAI ha limitado la solicitud. Revisa la cuota de la API y vuelve a intentarlo.",
        )
    if isinstance(error, APITimeoutError):
        return AppError(504, "openai_timeout", "OpenAI ha tardado demasiado. Vuelve a intentarlo.")
    if isinstance(error, APIConnectionError):
        return AppError(503, "openai_connection", "No se pudo conectar con OpenAI.")
    if isinstance(error, APIStatusError):
        return AppError(
            502,
            "openai_error",
            "OpenAI no pudo procesar la solicitud. Revisa el modelo configurado.",
        )
    return AppError(
        500, "processing_error", "No se pudo completar la operación. Puedes volver a intentarlo."
    )


class IndexService:
    def __init__(
        self,
        settings: Settings,
        repository: AnalysisRepository,
        embedding_factory: Callable | None = None,
        tokenizer: Callable | None = None,
    ):
        self.settings = settings
        self.repository = repository
        self.storage = IndexStorage(settings.data_dir)
        self.embedding_factory = embedding_factory
        self.tokenizer = tokenizer

    def require_key(self) -> None:
        if not self.settings.openai_configured:
            raise AppError(
                503,
                "openai_not_configured",
                "Configura OPENAI_API_KEY en backend/.env para usar OpenAI.",
            )

    def _model(self):
        if self.embedding_factory:
            return self.embedding_factory()
        self.require_key()
        from llama_index.embeddings.openai import OpenAIEmbedding

        return OpenAIEmbedding(
            model=self.settings.openai_embedding_model,
            dimensions=self.settings.embedding_dimensions,
            api_key=self.settings.openai_api_key.get_secret_value(),
            embed_batch_size=self.settings.embedding_batch_size,
            timeout=self.settings.openai_timeout,
            max_retries=0,
        )

    @staticmethod
    def _invoke(operation: Callable, check: Callable = lambda: None):
        from openai import APIStatusError

        for attempt in range(3):
            check()
            try:
                return operation()
            except AppError:
                raise
            except Exception as exc:
                safe = provider_error(exc)
                transient = safe.code in (
                    "openai_rate_limit",
                    "openai_timeout",
                    "openai_connection",
                ) or (isinstance(exc, APIStatusError) and exc.status_code >= 500)
                if not transient or attempt == 2:
                    raise safe from None
                time.sleep(0.5 * (2**attempt))

    def _configuration(self) -> dict:
        return {
            "format_version": 1,
            "llama_index_version": version("llama-index-core"),
            "embedding_model": self.settings.openai_embedding_model,
            "dimensions": self.settings.embedding_dimensions,
            "chunk_size": self.settings.chunk_size,
            "chunk_overlap": self.settings.chunk_overlap,
        }

    def _fingerprint(self, analysis_id: UUID) -> str:
        documents = self.repository.documents(analysis_id, 0, self.settings.max_pdfs).items
        data = sorted((str(d.id), d.relative_path, d.sha256, d.page_count) for d in documents)
        return hashlib.sha256(json.dumps(data, ensure_ascii=False).encode()).hexdigest()

    def validate(self, analysis_id: UUID) -> dict:
        manifest = self.storage.manifest(analysis_id)
        if (
            manifest.get("analysis_id") != str(analysis_id)
            or manifest.get("configuration") != self._configuration()
            or manifest.get("source_fingerprint") != self._fingerprint(analysis_id)
        ):
            raise AppError(
                409,
                "index_incompatible",
                "La configuración o los documentos han cambiado. Vuelve a crear el índice.",
            )
        return manifest

    def recover(self) -> None:
        current = self.repository.current()
        if current and current.status == "ready":
            try:
                self.validate(current.id)
            except AppError as exc:
                self.repository.update(
                    current.id, status="prepared", phase="completed", error=exc.message
                )
                current = self.repository.current()
        active = current.id if current and current.status == "ready" else None
        self.storage.cleanup(active, startup=True)

    def build(self, analysis_id: UUID, stopping: Callable[[], bool]) -> None:
        from llama_index.core import VectorStoreIndex
        from llama_index.core.node_parser import SentenceSplitter
        from llama_index.core.schema import TextNode

        stage = None

        def check():
            if stopping() or not self.repository.is_current(analysis_id):
                raise Superseded

        try:
            check()
            self.require_key()
            self.storage.cleanup(None)
            documents = {
                d.id: d
                for d in self.repository.documents(analysis_id, 0, self.settings.max_pdfs).items
            }
            splitter = SentenceSplitter(
                chunk_size=self.settings.chunk_size,
                chunk_overlap=self.settings.chunk_overlap,
                tokenizer=self.tokenizer,
            )
            nodes = []
            for page in self.repository.pages(analysis_id):
                check()
                source = documents[page.document_id]
                for text in splitter.split_text(page.text):
                    metadata = {
                        "analysis_id": str(analysis_id),
                        "document_id": str(page.document_id),
                        "file_name": source.file_name,
                        "relative_path": source.relative_path,
                        "page_number": page.page_number,
                        "page_label": page.page_label,
                    }
                    nodes.append(
                        TextNode(
                            text=text,
                            metadata=metadata,
                            excluded_embed_metadata_keys=list(metadata),
                        )
                    )
                    if len(nodes) > self.settings.max_chunks:
                        raise AppError(
                            422,
                            "chunk_limit",
                            "Se supera el límite de fragmentos. Selecciona menos documentos.",
                        )
            if not nodes:
                raise AppError(
                    409, "no_text", "La revisión no contiene texto. Vuelve a revisar los PDFs."
                )
            check()
            self.repository.update(analysis_id, phase="embeddings", chunk_count=len(nodes))
            model = self._model()
            batch_size = self.settings.embedding_batch_size
            for start in range(0, len(nodes), batch_size):
                check()
                batch = nodes[start : start + batch_size]
                vectors = self._invoke(
                    lambda batch=batch: model.get_text_embedding_batch(
                        [node.text for node in batch]
                    ),
                    check,
                )
                if len(vectors) != len(batch) or any(
                    len(vector) != self.settings.embedding_dimensions
                    or any(not math.isfinite(value) for value in vector)
                    for vector in vectors
                ):
                    raise ValueError("Invalid embedding shape or values")
                check()
                for node, vector in zip(batch, vectors, strict=True):
                    node.embedding = vector
                self.repository.update(analysis_id, embedded_count=start + len(batch))
            check()
            self.repository.update(analysis_id, phase="persistence")
            index = VectorStoreIndex(
                nodes, embed_model=model, show_progress=False, transformations=[splitter]
            )
            stage = self.storage.new_stage(analysis_id)
            index.storage_context.persist(persist_dir=str(stage))
            manifest = {
                "analysis_id": str(analysis_id),
                "configuration": self._configuration(),
                "source_fingerprint": self._fingerprint(analysis_id),
                "node_count": len(nodes),
                "files": self.storage.checksums(stage),
            }
            (stage / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
            check()
            if not self.repository.publish_index(
                analysis_id,
                lambda: self.storage.publish(analysis_id, stage),
                self.settings.openai_embedding_model,
            ):
                raise Superseded
        except (AppError, Superseded):
            raise
        except Exception as exc:
            raise provider_error(exc) from None
        finally:
            if stage:
                self.storage.remove_stage(stage)
            current = self.repository.current()
            self.storage.cleanup(current.id if current and current.status == "ready" else None)

    def search(self, analysis_id: UUID, request: SearchRequest) -> SearchResponse:
        from llama_index.core import StorageContext, load_index_from_storage
        from llama_index.core.node_parser import SentenceSplitter
        from llama_index.core.schema import QueryBundle

        current = self.repository.get(analysis_id)
        if current.status != "ready":
            raise AppError(409, "index_not_ready", "Crea el índice antes de buscar fragmentos.")
        self.require_key()
        try:
            self.validate(analysis_id)
            model = self._model()
            index = load_index_from_storage(
                StorageContext.from_defaults(persist_dir=str(self.storage.final_path(analysis_id))),
                embed_model=model,
                transformations=[
                    SentenceSplitter(
                        chunk_size=self.settings.chunk_size,
                        chunk_overlap=self.settings.chunk_overlap,
                        tokenizer=self.tokenizer,
                    )
                ],
            )
            vector = self._invoke(
                lambda: model.get_query_embedding(request.query),
                lambda: self.repository.get(analysis_id),
            )
            if len(vector) != self.settings.embedding_dimensions or not all(
                map(math.isfinite, vector)
            ):
                raise ValueError("Invalid query embedding")
            results = index.as_retriever(similarity_top_k=request.top_k).retrieve(
                QueryBundle(query_str=request.query, embedding=vector)
            )
            self.repository.get(
                analysis_id
            )  # Reject results if the folder changed during retrieval.
            sources = []
            for result in results:
                metadata = result.node.metadata
                if metadata.get("analysis_id") != str(analysis_id):
                    raise AppError(
                        409, "index_incompatible", "El índice no corresponde a la revisión actual."
                    )
                sources.append(
                    SearchSource(
                        id=result.node.node_id,
                        document_id=metadata["document_id"],
                        file_name=metadata["file_name"],
                        relative_path=metadata["relative_path"],
                        page_number=metadata["page_number"],
                        page_label=metadata["page_label"],
                        excerpt=result.node.text[:2000],
                        similarity=result.score,
                    )
                )
            return SearchResponse(analysis_id=analysis_id, sources=sources)
        except AppError as exc:
            if exc.code in ("index_incomplete", "index_incompatible"):
                self.repository.demote_index(analysis_id, exc.message)
            raise
        except Exception as exc:
            if not self.repository.is_current(analysis_id):
                self.repository.get(analysis_id)
            raise provider_error(exc) from None
