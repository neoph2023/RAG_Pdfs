import asyncio
import logging
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

from app.core.config import Settings
from app.core.errors import AppError
from app.schemas.analyses import AnalysisResponse, CreateAnalysisRequest
from app.services.discovery import Superseded, discover_pdfs
from app.services.filesystem import FolderService
from app.services.pdf_extraction import extract_pdf
from app.storage.analyses import AnalysisRepository

logger = logging.getLogger(__name__)


class AnalysisManager:
    """One worker, at most one pending analysis, and stale-result rejection in SQLite."""

    def __init__(self, settings: Settings, repository: AnalysisRepository):
        self.settings = settings
        self.repository = repository
        self.wake = asyncio.Event()
        self.stopping = False
        self.task: asyncio.Task | None = None

    def start(self) -> None:
        self.task = asyncio.create_task(self._run())

    async def close(self) -> None:
        self.stopping = True
        self.wake.set()
        if self.task:
            await self.task

    async def submit(self, request: CreateAnalysisRequest) -> AnalysisResponse:
        root = await asyncio.to_thread(
            FolderService(self.settings).validate_directory, request.directory_path
        )
        now = datetime.now(UTC)
        analysis = AnalysisResponse(
            id=uuid4(),
            directory_path=str(root),
            recursive=request.recursive,
            status="queued",
            phase="discovery",
            created_at=now,
            updated_at=now,
            pdf_count=None,
            processed_count=0,
            readable_count=0,
            page_count=0,
            text_page_count=0,
            warnings=[],
            error=None,
        )
        await asyncio.to_thread(self.repository.replace, analysis)
        self.wake.set()
        return analysis

    async def delete(self, analysis_id: UUID) -> None:
        await asyncio.to_thread(self.repository.delete, analysis_id)
        self.wake.set()

    async def _run(self) -> None:
        while not self.stopping:
            await self.wake.wait()
            self.wake.clear()
            if self.stopping:
                break
            current = await asyncio.to_thread(self.repository.current)
            if not current or current.status != "queued":
                continue
            await self._process(current)
            # A replacement may arrive while the old file is being parsed in a thread.
            current = await asyncio.to_thread(self.repository.current)
            if current and current.status == "queued":
                self.wake.set()

    async def _process(self, analysis: AnalysisResponse) -> None:
        analysis_id = analysis.id
        try:
            root = Path(analysis.directory_path)
            documents, warnings = await asyncio.to_thread(
                discover_pdfs,
                root,
                analysis.recursive,
                analysis_id,
                self.settings,
                self.repository,
            )
            if not await asyncio.to_thread(
                self.repository.discover, analysis_id, documents, warnings
            ):
                return
            if not documents:
                raise AppError(422, "no_pdfs", "No se encontraron PDFs en la carpeta seleccionada.")
            pages_used = 0
            for document in documents:
                if self.stopping or not await asyncio.to_thread(
                    self.repository.is_current, analysis_id
                ):
                    return
                completed, pages = await asyncio.to_thread(
                    extract_pdf, root, document, self.settings.max_pages - pages_used, self.settings
                )
                if not await asyncio.to_thread(self.repository.complete_document, completed, pages):
                    return
                pages_used += completed.page_count
            current = await asyncio.to_thread(self.repository.get, analysis_id)
            if not current.readable_count:
                raise AppError(
                    422,
                    "no_readable_pdfs",
                    "Ningún PDF contiene texto que se pueda leer. "
                    "Revisa los avisos de cada documento.",
                )
            await asyncio.to_thread(
                self.repository.update, analysis_id, status="prepared", phase="completed"
            )
        except Superseded:
            return
        except AppError as exc:
            await asyncio.to_thread(
                self.repository.update, analysis_id, status="failed", error=exc.message
            )
        except Exception:
            logger.exception("PDF review failed for analysis %s", analysis_id)
            await asyncio.to_thread(
                self.repository.update,
                analysis_id,
                status="failed",
                error="No se pudo completar la revisión. Vuelve a intentarlo.",
            )
