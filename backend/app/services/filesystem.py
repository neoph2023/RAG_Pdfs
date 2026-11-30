import os
from pathlib import Path

from app.core.config import Settings
from app.core.errors import AppError
from app.schemas.folders import FolderEntry, FolderListing


class FolderAccessError(AppError):
    pass


class FolderService:
    """Read-only folder navigation restricted to configured document roots."""

    def __init__(self, settings: Settings):
        self.data_dir = settings.data_dir.resolve()
        self.roots = [p.expanduser().resolve() for p in settings.document_roots] or [
            Path.home().resolve()
        ]

    def is_allowed(self, path: Path) -> bool:
        return any(path.is_relative_to(root) for root in self.roots) and not (
            path == self.data_dir or path.is_relative_to(self.data_dir)
        )

    def validate_directory(self, raw_path: str | None = None) -> Path:
        path = Path(raw_path.strip()).expanduser() if raw_path else self.roots[0]
        if not path.is_absolute():
            raise FolderAccessError(
                422, "invalid_path", "Escribe una ruta absoluta o que empiece por ~/."
            )
        try:
            resolved = path.resolve()
            if not self.is_allowed(resolved):
                raise FolderAccessError(
                    403,
                    "folder_not_allowed",
                    "Esta carpeta está fuera de las ubicaciones permitidas.",
                )
            if not resolved.exists():
                raise FolderAccessError(404, "folder_not_found", "La carpeta no existe.")
            if not resolved.is_dir():
                raise FolderAccessError(
                    422, "not_a_folder", "La ruta debe corresponder a una carpeta."
                )
            with os.scandir(resolved) as entries:
                next(entries, None)
            return resolved
        except PermissionError as exc:
            raise FolderAccessError(
                403, "folder_unreadable", "No hay permiso para abrir esta carpeta."
            ) from exc
        except OSError as exc:
            raise FolderAccessError(
                422, "invalid_path", "No se pudo abrir la carpeta. Revisa la ruta y los permisos."
            ) from exc

    def list_folders(self, raw_path: str | None = None) -> FolderListing:
        resolved = self.validate_directory(raw_path)
        try:
            folders: list[FolderEntry] = []
            pdf_count = 0
            with os.scandir(resolved) as entries:
                for entry in entries:
                    if entry.name.startswith(".") or entry.is_symlink():
                        continue
                    if entry.is_dir(follow_symlinks=False) and self.is_allowed(Path(entry.path)):
                        folders.append(FolderEntry(name=entry.name, path=entry.path))
                    elif (
                        entry.is_file(follow_symlinks=False)
                        and Path(entry.name).suffix.lower() == ".pdf"
                    ):
                        pdf_count += 1
            folders.sort(key=lambda folder: folder.name.casefold())
            return FolderListing(
                path=str(resolved),
                name=resolved.name or str(resolved),
                parent_path=str(resolved.parent) if self.is_allowed(resolved.parent) else None,
                folders=folders[:1000],
                pdf_count=pdf_count,
                truncated=len(folders) > 1000,
            )
        except PermissionError as exc:
            raise FolderAccessError(
                403, "folder_unreadable", "No hay permiso para abrir esta carpeta."
            ) from exc
        except OSError as exc:
            raise FolderAccessError(
                422, "invalid_path", "No se pudo abrir la carpeta. Revisa la ruta y los permisos."
            ) from exc
