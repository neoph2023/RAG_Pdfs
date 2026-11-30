from pathlib import Path
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.services.filesystem import FolderAccessError, FolderService


@pytest.fixture
def settings(tmp_path):
    return Settings(_env_file=None, document_roots=[tmp_path]).model_copy(
        update={"data_dir": tmp_path / "runtime"}
    )


def test_lists_only_visible_real_folders_and_counts_pdfs(settings, tmp_path):
    (tmp_path / "Carpeta con acentos á").mkdir()
    (tmp_path / "zeta").mkdir()
    (tmp_path / ".oculta").mkdir()
    (tmp_path / "documento.pdf").write_bytes(b"not read by the folder browser")
    (tmp_path / "OTRO.PDF").write_bytes(b"not read by the folder browser")
    (tmp_path / "nota.txt").write_text("ignored")
    (tmp_path / "enlace").symlink_to(tmp_path / "zeta", target_is_directory=True)
    listing = FolderService(settings).list_folders(str(tmp_path))
    assert [folder.name for folder in listing.folders] == ["Carpeta con acentos á", "zeta"]
    assert listing.pdf_count == 2
    assert listing.parent_path is None


def test_navigation_stays_inside_root(settings, tmp_path):
    child = tmp_path / "subcarpeta"
    child.mkdir()
    listing = FolderService(settings).list_folders(str(child))
    assert listing.parent_path == str(tmp_path)
    with pytest.raises(FolderAccessError) as failure:
        FolderService(settings).list_folders(str(tmp_path.parent))
    assert failure.value.status == 403


def test_rejects_symlink_that_escapes_root(settings, tmp_path):
    link = tmp_path / "outside"
    link.symlink_to(tmp_path.parent, target_is_directory=True)
    with pytest.raises(FolderAccessError) as failure:
        FolderService(settings).list_folders(str(link))
    assert failure.value.code == "folder_not_allowed"


def test_excludes_application_storage(settings, tmp_path):
    settings = settings.model_copy(update={"data_dir": tmp_path / "data"})
    settings.data_dir.mkdir()
    service = FolderService(settings)
    assert service.list_folders(str(tmp_path)).folders == []
    with pytest.raises(FolderAccessError):
        service.list_folders(str(settings.data_dir))


@pytest.mark.parametrize("path, expected", [("relative", 422), ("missing", 404), ("file", 422)])
def test_invalid_paths_have_structured_errors(settings, tmp_path, path, expected):
    (tmp_path / "file").write_text("not a directory")
    selected = "relative/path" if path == "relative" else str(tmp_path / path)
    with TestClient(create_app(settings)) as client:
        response = client.get("/api/v1/folders?" + urlencode({"path": selected}))
        assert response.status_code == expected
        assert response.json()["request_id"]
        assert response.json()["error"]["code"]


def test_endpoint_defaults_to_configured_root(settings, tmp_path):
    with TestClient(create_app(settings)) as client:
        response = client.get("/api/v1/folders")
        assert response.status_code == 200
        assert response.json()["path"] == str(tmp_path)
        assert response.headers["cache-control"] == "no-store"


def test_permission_failure_is_explained(settings, monkeypatch):
    def denied(*args, **kwargs):
        raise PermissionError("test permission failure")

    monkeypatch.setattr("app.services.filesystem.os.scandir", denied)
    with pytest.raises(FolderAccessError) as failure:
        FolderService(settings).list_folders()
    assert failure.value.status == 403
    assert failure.value.code == "folder_unreadable"


def test_expands_home_directory(settings, monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    listing = FolderService(settings).list_folders("~/")
    assert Path(listing.path) == tmp_path
