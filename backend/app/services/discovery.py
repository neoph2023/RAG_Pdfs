import os
from collections.abc import Callable
from pathlib import Path
from uuid import UUID, uuid4

from app.core.config import Settings
from app.core.errors import AppError
from app.schemas.analyses import DocumentResponse
from app.services.filesystem import FolderService
from app.storage.analyses import AnalysisRepository


class Superseded(Exception):
    """Cooperative cancellation: this analysis no longer owns the active collection."""


def discover_pdfs(
    root: Path,
    recursive: bool,
    analysis_id: UUID,
    settings: Settings,
    repository: AnalysisRepository,
) -> tuple[list[DocumentResponse], list[str]]:
    paths, warnings = scan_pdf_paths(
        root, recursive, settings, lambda: not repository.is_current(analysis_id)
    )
    return [
        DocumentResponse(
            id=uuid4(),
            analysis_id=analysis_id,
            file_name=path.name,
            relative_path=str(path.relative_to(root)),
            status="pending",
            size_bytes=size,
            page_count=0,
            text_page_count=0,
            sha256=None,
            preview=None,
            warnings=[],
        )
        for path, size in paths
    ], warnings


def scan_pdf_paths(
    root: Path,
    recursive: bool,
    settings: Settings,
    cancelled: Callable[[], bool] = lambda: False,
) -> tuple[list[tuple[Path, int]], list[str]]:
    policy = FolderService(settings)
    stack = [root]
    paths: list[tuple[Path, int]] = []
    warnings: list[str] = []
    visited = 0
    while stack:
        if cancelled():
            raise Superseded
        directory = stack.pop()
        # Recheck immediately before traversal; never walk symlink directories.
        if directory.is_symlink() or not policy.is_allowed(directory.resolve()):
            warnings.append(f"Carpeta omitida por cambio de ubicación: {directory.name}")
            continue
        try:
            with os.scandir(directory) as entries:
                for entry in entries:
                    visited += 1
                    if visited > settings.max_scan_entries:
                        raise AppError(
                            422,
                            "scan_limit",
                            "La carpeta es demasiado amplia. "
                            "Selecciona una subcarpeta con menos archivos.",
                        )
                    if visited % 128 == 0 and cancelled():
                        raise Superseded
                    if entry.name.startswith(".") or entry.is_symlink():
                        continue
                    path = Path(entry.path)
                    if entry.is_dir(follow_symlinks=False):
                        if recursive and policy.is_allowed(path):
                            stack.append(path)
                    elif entry.is_file(follow_symlinks=False) and path.suffix.lower() == ".pdf":
                        paths.append((path, entry.stat(follow_symlinks=False).st_size))
                        if len(paths) > settings.max_pdfs:
                            raise AppError(
                                422,
                                "pdf_limit",
                                f"Se supera el límite de "
                                f"{settings.max_pdfs} PDFs. Selecciona una carpeta menor.",
                            )
        except OSError:
            warnings.append(f"No se pudo revisar la carpeta: {directory.relative_to(root) or '.'}")
    paths.sort(key=lambda item: str(item[0].relative_to(root)).casefold())
    return paths, warnings
