import hashlib
import json
import logging
import shutil
from pathlib import Path
from uuid import UUID, uuid4

from app.core.errors import AppError

logger = logging.getLogger(__name__)


class IndexStorage:
    """JSON-based LlamaIndex stores; directories are generated from UUIDs, never user paths."""

    def __init__(self, data_dir: Path):
        self.indexes = data_dir / "indexes"
        self.staging = data_dir / "tmp" / "indexes"
        self.indexes.mkdir(parents=True, exist_ok=True)
        self.staging.mkdir(parents=True, exist_ok=True)

    def final_path(self, analysis_id: UUID) -> Path:
        return self.indexes / str(analysis_id)

    def new_stage(self, analysis_id: UUID) -> Path:
        path = self.staging / str(analysis_id) / str(uuid4())
        path.mkdir(parents=True)
        return path

    @staticmethod
    def checksums(path: Path) -> dict[str, str]:
        return {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(path.glob("*.json"))
            if p.name != "manifest.json"
        }

    def publish(self, analysis_id: UUID, stage: Path) -> None:
        target = self.final_path(analysis_id)
        if target.exists():
            raise AppError(409, "index_exists", "El índice ya existe. Actualiza el estado.")
        stage.replace(target)

    def manifest(self, analysis_id: UUID) -> dict:
        path = self.final_path(analysis_id)
        try:
            if path.is_symlink():
                raise ValueError("Unexpected symbolic index directory")
            manifest = json.loads((path / "manifest.json").read_text())
            if manifest.get("files") != self.checksums(path):
                raise ValueError("Index files changed")
            return manifest
        except (OSError, ValueError, TypeError) as exc:
            raise AppError(
                409, "index_incomplete", "El índice está incompleto. Vuelve a crearlo."
            ) from exc

    @staticmethod
    def remove_stage(stage: Path) -> None:
        shutil.rmtree(stage, ignore_errors=True)
        # An empty UUID parent contains no artifacts and may safely be removed.
        try:
            stage.parent.rmdir()
        except OSError:
            pass

    def cleanup(self, active_id: UUID | None, *, startup: bool = False) -> None:
        for path in self.indexes.iterdir():
            try:
                parsed = UUID(path.name)
            except ValueError:
                continue
            if parsed != active_id and path.is_dir() and not path.is_symlink():
                try:
                    shutil.rmtree(path)
                except OSError:
                    logger.warning("Index cleanup pending for %s", parsed)
        if startup:
            for path in self.staging.iterdir():
                try:
                    UUID(path.name)
                except ValueError:
                    continue
                if path.is_dir() and not path.is_symlink():
                    try:
                        shutil.rmtree(path)
                    except OSError:
                        logger.warning("Staging cleanup pending for %s", path.name)
