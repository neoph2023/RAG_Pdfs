import hashlib
import threading
import time
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from scripts.create_demo_pdfs import write_pdf

from app.core.config import Settings
from app.main import create_app
from app.services.pdf_extraction import extract_pdf


@pytest.fixture
def setup(tmp_path):
    documents = tmp_path / "documents"
    documents.mkdir()
    settings = Settings(_env_file=None, document_roots=[documents]).model_copy(
        update={"data_dir": tmp_path / "runtime"}
    )
    return settings, documents


def submit(client, path, recursive=True):
    response = client.post(
        "/api/v1/analyses",
        json={
            "directory_path": str(path),
            "recursive": recursive,
        },
    )
    assert response.status_code == 202, response.text
    return response.json()["id"]


def finish(client, analysis_id):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        response = client.get(f"/api/v1/analyses/{analysis_id}")
        assert response.status_code == 200, response.text
        state = response.json()
        if state["status"] not in ("queued", "extracting"):
            return state
        time.sleep(0.01)
    pytest.fail("Background review did not finish")


def test_extracts_real_pdf_pages_and_ignores_other_files(setup):
    settings, root = setup
    write_pdf(root / "manual.PDF", ["Proyecto Atlas: cuatro personas.", "Entrega en diciembre."])
    (root / "ignore.txt").write_text("Must not be read")
    original = hashlib.sha256((root / "manual.PDF").read_bytes()).hexdigest()
    app = create_app(settings)
    with TestClient(app) as client:
        assert client.get("/api/v1/analyses/current").json() == {"analysis": None}
        analysis_id = submit(client, root)
        state = finish(client, analysis_id)
        assert state["status"] == "prepared"
        assert state["pdf_count"] == state["readable_count"] == 1
        assert state["page_count"] == state["text_page_count"] == 2
        items = client.get(f"/api/v1/analyses/{analysis_id}/documents").json()["items"]
        assert items[0]["file_name"] == "manual.PDF"
        assert "Atlas" in items[0]["preview"]
        assert items[0]["sha256"] == original
        pages = app.state.repository.pages(UUID(analysis_id))
        assert [page.page_number for page in pages] == [1, 2]
        assert [page.page_label for page in pages] == ["1", "2"]
        assert "diciembre" in pages[1].text
    assert hashlib.sha256((root / "manual.PDF").read_bytes()).hexdigest() == original


def test_recursion_filter_and_symlinks(setup):
    settings, root = setup
    write_pdf(root / "a.pdf", ["Root PDF"])
    write_pdf(root / "nested" / "b.PDF", ["Nested PDF"])
    write_pdf(root / ".hidden" / "hidden.pdf", ["Hidden"])
    (root / "link.pdf").symlink_to(root / "a.pdf")
    with TestClient(create_app(settings)) as client:
        assert finish(client, submit(client, root, recursive=False))["pdf_count"] == 1
        assert finish(client, submit(client, root, recursive=True))["pdf_count"] == 2


def test_unreadable_pdfs_have_individual_warnings(setup):
    settings, root = setup
    write_pdf(root / "valid.pdf", ["Valid content"])
    write_pdf(root / "blank.pdf", [""])
    write_pdf(root / "encrypted.pdf", ["Secret"], encrypted=True)
    (root / "broken.pdf").write_bytes(b"not a PDF")
    with TestClient(create_app(settings)) as client:
        analysis_id = submit(client, root)
        state = finish(client, analysis_id)
        assert state["status"] == "prepared"
        assert state["processed_count"] == 4
        assert state["readable_count"] == 1
        assert len(state["warnings"]) == 3
        docs = client.get(f"/api/v1/analyses/{analysis_id}/documents").json()["items"]
        statuses = {doc["file_name"]: doc["status"] for doc in docs}
        assert statuses == {
            "valid.pdf": "processed",
            "blank.pdf": "skipped",
            "encrypted.pdf": "skipped",
            "broken.pdf": "failed",
        }


@pytest.mark.parametrize("blank", [False, True])
def test_empty_or_unreadable_collection_fails_visibly(setup, blank):
    settings, root = setup
    if blank:
        write_pdf(root / "blank.pdf", [""])
    with TestClient(create_app(settings)) as client:
        state = finish(client, submit(client, root))
        assert state["status"] == "failed"
        assert state["readable_count"] == 0
        assert state["error"]


def test_replacement_purges_previous_text_and_invalidates_ids(setup):
    settings, root = setup
    write_pdf(root / "A" / "a.pdf", ["ALPHA_ONLY"])
    write_pdf(root / "B" / "b.pdf", ["BETA_ONLY"])
    app = create_app(settings)
    with TestClient(app) as client:
        old_id = submit(client, root / "A")
        finish(client, old_id)
        new_id = submit(client, root / "B")
        finish(client, new_id)
        assert client.get(f"/api/v1/analyses/{old_id}").status_code == 410
        assert client.get(f"/api/v1/analyses/{old_id}/documents").status_code == 410
        assert "ALPHA_ONLY" not in str(app.state.repository.pages(UUID(new_id)))
        assert "BETA_ONLY" in str(app.state.repository.pages(UUID(new_id)))
        with app.state.repository.connection() as db:
            assert db.execute("SELECT COUNT(*) FROM analyses").fetchone()[0] == 1
            assert db.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 1


def test_invalid_replacement_keeps_current_analysis(setup):
    settings, root = setup
    write_pdf(root / "a.pdf", ["Keep me"])
    with TestClient(create_app(settings)) as client:
        analysis_id = submit(client, root)
        finish(client, analysis_id)
        response = client.post("/api/v1/analyses", json={"directory_path": str(root / "missing")})
        assert response.status_code == 404
        assert client.get("/api/v1/analyses/current").json()["analysis"]["id"] == analysis_id


def test_stale_result_is_discarded_and_health_remains_responsive(setup, monkeypatch):
    settings, root = setup
    write_pdf(root / "A" / "a.pdf", ["ALPHA_ONLY"])
    write_pdf(root / "B" / "b.pdf", ["BETA_ONLY"])
    started, release = threading.Event(), threading.Event()

    def slow_extract(folder, *args):
        if folder.name == "A":
            started.set()
            assert release.wait(timeout=10)
        return extract_pdf(folder, *args)

    monkeypatch.setattr("app.services.analyses.extract_pdf", slow_extract)
    app = create_app(settings)
    with TestClient(app) as client:
        old_id = submit(client, root / "A")
        try:
            assert started.wait(timeout=5)
            assert client.get("/api/v1/health").status_code == 200
            new_id = submit(client, root / "B")
            assert client.get(f"/api/v1/analyses/{old_id}").status_code == 410
        finally:
            release.set()
        assert finish(client, new_id)["status"] == "prepared"
        assert "ALPHA_ONLY" not in str(app.state.repository.pages(UUID(new_id)))


def test_delete_purges_derived_data_but_preserves_originals(setup):
    settings, root = setup
    source = root / "a.pdf"
    write_pdf(source, ["Keep the original"])
    original = source.read_bytes()
    app = create_app(settings)
    with TestClient(app) as client:
        analysis_id = submit(client, root)
        finish(client, analysis_id)
        assert client.delete(f"/api/v1/analyses/{analysis_id}").status_code == 202
        assert client.get("/api/v1/analyses/current").json()["analysis"] is None
        assert client.get(f"/api/v1/analyses/{analysis_id}").status_code == 410
        with app.state.repository.connection() as db:
            assert db.execute("SELECT COUNT(*) FROM pages").fetchone()[0] == 0
    assert source.read_bytes() == original


def test_persistence_and_interrupted_job_recovery(setup):
    settings, root = setup
    write_pdf(root / "a.pdf", ["Persistent content"])
    with TestClient(create_app(settings)) as client:
        analysis_id = submit(client, root)
        finish(client, analysis_id)
    app = create_app(settings)
    with TestClient(app) as client:
        assert client.get("/api/v1/analyses/current").json()["analysis"]["id"] == analysis_id
        assert "Persistent content" in str(app.state.repository.pages(UUID(analysis_id)))
    app.state.repository.update(UUID(analysis_id), status="extracting")
    with TestClient(create_app(settings)) as client:
        state = client.get("/api/v1/analyses/current").json()["analysis"]
        assert state["status"] == "failed"
        assert "interrumpió" in state["error"]


@pytest.mark.parametrize("limit", ["max_pdfs", "max_pages", "max_scan_entries"])
def test_limits_fail_without_silent_truncation(setup, limit):
    settings, root = setup
    settings = settings.model_copy(update={limit: 1})
    write_pdf(root / "a.pdf", ["One", "Two"])
    write_pdf(root / "b.pdf", ["Three"])
    with TestClient(create_app(settings)) as client:
        state = finish(client, submit(client, root))
        assert state["status"] == "failed"
        assert state["error"]


def test_large_pdf_is_skipped_with_warning(setup):
    settings, root = setup
    settings = settings.model_copy(update={"max_pdf_bytes": 1500})
    write_pdf(root / "small.pdf", ["Small content"])
    (root / "large.pdf").write_bytes(b"x" * 2000)
    with TestClient(create_app(settings)) as client:
        state = finish(client, submit(client, root))
        assert state["status"] == "prepared"
        assert state["readable_count"] == 1
        assert "tamaño" in str(state["warnings"])


def test_documents_pagination_and_invalid_inputs(setup):
    settings, root = setup
    write_pdf(root / "a.pdf", ["One"])
    write_pdf(root / "b.pdf", ["Two"])
    with TestClient(create_app(settings)) as client:
        analysis_id = submit(client, root)
        finish(client, analysis_id)
        listing = client.get(f"/api/v1/analyses/{analysis_id}/documents?offset=1&limit=1").json()
        assert listing["total"] == 2
        assert len(listing["items"]) == 1
        assert listing["items"][0]["file_name"] == "b.pdf"
        assert client.get(f"/api/v1/analyses/{uuid4()}").status_code == 404
        assert client.get("/api/v1/analyses/invalid").status_code == 422
        assert client.post("/api/v1/analyses", json={"directory_path": " "}).status_code == 422


def test_reanalyzing_same_path_creates_new_id(setup):
    settings, root = setup
    write_pdf(root / "a.pdf", ["One"])
    with TestClient(create_app(settings)) as client:
        old_id = submit(client, root)
        finish(client, old_id)
        new_id = submit(client, root)
        assert new_id != old_id
        assert finish(client, new_id)["status"] == "prepared"
        assert client.get(f"/api/v1/analyses/{old_id}").status_code == 410


def test_preview_counts_nested_pdfs_without_creating_an_analysis(setup):
    settings, root = setup
    write_pdf(root / "pdfs_1" / "a.pdf", ["One"])
    write_pdf(root / "pdfs_2" / "b.PDF", ["Two"])
    (root / "ignore.txt").write_text("Not a PDF")
    with TestClient(create_app(settings)) as client:
        direct = client.get(
            "/api/v1/folders/preview", params={"path": str(root), "recursive": False}
        )
        recursive = client.get(
            "/api/v1/folders/preview", params={"path": str(root), "recursive": True}
        )
        assert direct.json()["pdf_count"] == 0
        assert recursive.json()["pdf_count"] == 2
        assert client.get("/api/v1/analyses/current").json() == {"analysis": None}
