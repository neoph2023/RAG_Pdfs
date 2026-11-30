from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import PROJECT_ROOT, Settings
from app.main import create_app


def isolated_settings(tmp_path, **values):
    return Settings(_env_file=None, **values).model_copy(update={"data_dir": tmp_path / "runtime"})


def test_health_needs_no_api_key_and_exposes_no_secret(tmp_path):
    settings = isolated_settings(tmp_path, openai_api_key="")
    with TestClient(create_app(settings)) as client:
        response = client.get("/api/v1/health")
        assert response.status_code == 200
        assert response.json()["openai_configured"] is False
        assert response.json()["analysis_available"] is True
        assert response.json()["chat_available"] is False
        assert response.headers["cache-control"] == "no-store"
        assert response.headers["x-request-id"]


def test_health_only_exposes_whether_a_key_is_set(tmp_path):
    secret = "test-key-that-must-not-leak"
    with TestClient(create_app(isolated_settings(tmp_path, openai_api_key=secret))) as client:
        response = client.get("/api/v1/health")
        assert response.json()["openai_configured"] is True
        assert secret not in response.text


def test_paths_do_not_depend_on_current_directory(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    settings = Settings(_env_file=None, data_dir="data")
    assert settings.data_dir == PROJECT_ROOT / "data"
    with pytest.raises(ValidationError):
        Settings(_env_file=None, data_dir=Path("../outside"))


def test_missing_route_has_structured_error(tmp_path):
    with TestClient(create_app(isolated_settings(tmp_path))) as client:
        response = client.get("/api/v1/missing")
        assert response.status_code == 404
        assert response.json()["error"]["message"] == "Recurso no encontrado."
        assert response.json()["request_id"] == response.headers["x-request-id"]


def test_contract_export_does_not_require_lifespan(monkeypatch):
    def forbidden_startup(self):
        raise AssertionError("Exporting contracts must not initialize resources")

    monkeypatch.setattr(Settings, "prepare_directories", forbidden_startup)
    schema = create_app(Settings(_env_file=None)).openapi()
    assert schema["paths"]["/api/v1/health"]["get"]["operationId"] == "get_health"
