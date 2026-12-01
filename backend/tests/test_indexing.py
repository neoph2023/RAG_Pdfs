import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from uuid import UUID

import httpx
import pytest
from fastapi.testclient import TestClient
from llama_index.core.embeddings import BaseEmbedding
from openai import AuthenticationError, RateLimitError
from pydantic import PrivateAttr
from scripts.create_demo_pdfs import write_pdf

from app.core.config import Settings
from app.main import create_app


class WordEmbedding(BaseEmbedding):
    _texts: list[str] = PrivateAttr(default_factory=list)
    _queries: list[str] = PrivateAttr(default_factory=list)
    _batch_sizes: list[int] = PrivateAttr(default_factory=list)

    def _get_text_embeddings(self, texts):
        self._batch_sizes.append(len(texts))
        return super()._get_text_embeddings(texts)

    @staticmethod
    def vector(text):
        words = text.lower()
        return [1.0] + [
            float(words.count(word))
            for word in ("atlas", "boreal", "verde", "presupuesto", "entrega", "personas", "alpha")
        ]

    def _get_text_embedding(self, text):
        self._texts.append(text)
        return self.vector(text)

    def _get_query_embedding(self, query):
        self._queries.append(query)
        return self.vector(query)

    async def _aget_query_embedding(self, query):
        return self._get_query_embedding(query)


@pytest.fixture
def fixture(tmp_path):
    root = tmp_path / "documents"
    root.mkdir()
    settings = Settings(
        _env_file=None,
        openai_api_key="test-secret-never-persist",
        document_roots=[root],
        embedding_dimensions=8,
        chunk_size=128,
        chunk_overlap=16,
        embedding_batch_size=2,
    ).model_copy(update={"data_dir": tmp_path / "runtime"})
    model = WordEmbedding()
    return settings, root, model


def app_for(settings, model):
    return create_app(settings, embedding_factory=lambda: model, tokenizer=str.split)


def wait_for(client, analysis_id, statuses):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        state = client.get(f"/api/v1/analyses/{analysis_id}").json()
        if state["status"] in statuses:
            return state
        time.sleep(0.01)
    pytest.fail("Index operation did not finish")


def prepare(client, root):
    response = client.post("/api/v1/analyses", json={"directory_path": str(root)})
    assert response.status_code == 202
    analysis_id = response.json()["id"]
    assert wait_for(client, analysis_id, ["prepared", "failed"])["status"] == "prepared"
    return analysis_id


def build(client, analysis_id):
    response = client.post(f"/api/v1/analyses/{analysis_id}/index")
    assert response.status_code == 202, response.text
    state = wait_for(client, analysis_id, ["ready", "prepared"])
    assert state["status"] == "ready", state["error"]
    return state


def test_build_search_and_manifest_preserve_source_metadata(fixture):
    settings, root, model = fixture
    write_pdf(
        root / "plans.pdf",
        [
            "El proyecto Atlas tiene cuatro personas y una entrega en diciembre.",
            "El proyecto Boreal usa el color verde y otro presupuesto.",
        ],
    )
    app = app_for(settings, model)
    with TestClient(app) as client:
        analysis_id = prepare(client, root)
        state = build(client, analysis_id)
        assert state["chunk_count"] == state["embedded_count"] == 2
        assert state["embedding_model"] == settings.openai_embedding_model
        result = client.post(
            f"/api/v1/analyses/{analysis_id}/search",
            json={
                "query": "Boreal verde",
                "top_k": 1,
            },
        )
        assert result.status_code == 200, result.text
        source = result.json()["sources"][0]
        assert source["page_number"] == 2
        assert source["page_label"] == "2"
        assert source["relative_path"] == source["file_name"] == "plans.pdf"
        assert "Boreal" in source["excerpt"]
        assert source["document_id"]
        assert source["similarity"] is not None
        assert len(model._texts) == 2  # Precomputed vectors are not sent twice by VectorStoreIndex.
        assert all(str(root) not in text and "plans.pdf" not in text for text in model._texts)
        path = settings.data_dir / "indexes" / analysis_id
        manifest = json.loads((path / "manifest.json").read_text())
        assert manifest["node_count"] == 2
        assert manifest["configuration"]["dimensions"] == 8
        for file in path.iterdir():
            assert "test-secret-never-persist" not in file.read_text()


def test_restore_search_does_not_reembed_documents(fixture):
    settings, root, model = fixture
    write_pdf(root / "a.pdf", ["Atlas entrega diciembre"])
    with TestClient(app_for(settings, model)) as client:
        analysis_id = prepare(client, root)
        build(client, analysis_id)
    count = len(model._texts)
    with TestClient(app_for(settings, model)) as client:
        assert client.get("/api/v1/analyses/current").json()["analysis"]["status"] == "ready"
        assert (
            client.post(
                f"/api/v1/analyses/{analysis_id}/search", json={"query": "Atlas"}
            ).status_code
            == 200
        )
        build(client, analysis_id)  # Idempotent: an already-ready index is reused.
        assert len(model._texts) == count


def test_chunks_stay_on_their_page_and_batches_are_bounded(fixture):
    settings, root, model = fixture
    write_pdf(root / "a.pdf", ["Atlas entrega personas. " * 250, "Boreal verde presupuesto."])
    with TestClient(app_for(settings, model)) as client:
        analysis_id = prepare(client, root)
        state = build(client, analysis_id)
        assert state["chunk_count"] > 2
        assert max(model._batch_sizes) <= settings.embedding_batch_size
        result = client.post(
            f"/api/v1/analyses/{analysis_id}/search", json={"query": "Boreal verde", "top_k": 1}
        )
        assert result.json()["sources"][0]["page_number"] == 2


def test_missing_key_and_unready_state_are_rejected(fixture):
    settings, root, model = fixture
    write_pdf(root / "a.pdf", ["Atlas"])
    no_key = settings.model_copy(
        update={"openai_api_key": Settings(_env_file=None, openai_api_key="").openai_api_key}
    )
    with TestClient(app_for(no_key, model)) as client:
        analysis_id = prepare(client, root)
        assert client.post(f"/api/v1/analyses/{analysis_id}/index").status_code == 503
        assert (
            client.post(
                f"/api/v1/analyses/{analysis_id}/search", json={"query": "Atlas"}
            ).status_code
            == 409
        )
        assert len(model._texts) == 0


@pytest.mark.parametrize("error_type", [AuthenticationError, RateLimitError])
def test_provider_errors_are_safe_and_retryable(fixture, monkeypatch, error_type):
    settings, root, model = fixture
    write_pdf(root / "a.pdf", ["Atlas"])
    response = httpx.Response(
        401 if error_type is AuthenticationError else 429,
        request=httpx.Request("POST", "https://api.openai.com/v1/embeddings"),
    )

    def fail(self, text):
        raise error_type("test-secret-never-persist", response=response, body=None)

    with TestClient(app_for(settings, model)) as client:
        analysis_id = prepare(client, root)
        with monkeypatch.context() as patch:
            patch.setattr(WordEmbedding, "_get_text_embedding", fail)
            assert client.post(f"/api/v1/analyses/{analysis_id}/index").status_code == 202
            state = wait_for(client, analysis_id, ["prepared"])
            assert state["error"]
            assert "test-secret-never-persist" not in json.dumps(state)
            assert not (settings.data_dir / "indexes" / analysis_id).exists()
        build(client, analysis_id)


def test_chunk_limit_fails_before_any_embeddings(fixture):
    settings, root, model = fixture
    settings = settings.model_copy(update={"max_chunks": 1})
    write_pdf(root / "a.pdf", ["Atlas " * 500])
    with TestClient(app_for(settings, model)) as client:
        analysis_id = prepare(client, root)
        client.post(f"/api/v1/analyses/{analysis_id}/index")
        state = wait_for(client, analysis_id, ["prepared"])
        assert "fragmentos" in state["error"]
        assert model._texts == []


@pytest.mark.parametrize("operation", ["replace", "delete"])
def test_indexing_cancellation_discards_late_vectors(fixture, monkeypatch, operation):
    settings, root, model = fixture
    write_pdf(root / "A" / "a.pdf", ["ALPHA Atlas"])
    write_pdf(root / "B" / "b.pdf", ["Boreal verde"])
    started, release = threading.Event(), threading.Event()
    original = WordEmbedding._get_text_embedding

    def blocking(self, text):
        if "ALPHA" in text:
            started.set()
            assert release.wait(10)
        return original(self, text)

    monkeypatch.setattr(WordEmbedding, "_get_text_embedding", blocking)
    with TestClient(app_for(settings, model)) as client:
        old_id = prepare(client, root / "A")
        client.post(f"/api/v1/analyses/{old_id}/index")
        try:
            assert started.wait(5)
            assert client.get("/api/v1/health").status_code == 200
            assert client.post(f"/api/v1/analyses/{old_id}/index").status_code == 409
            if operation == "replace":
                response = client.post("/api/v1/analyses", json={"directory_path": str(root / "B")})
                new_id = response.json()["id"]
            else:
                assert client.delete(f"/api/v1/analyses/{old_id}").status_code == 202
            assert client.get(f"/api/v1/analyses/{old_id}").status_code == 410
        finally:
            release.set()
        if operation == "replace":
            wait_for(client, new_id, ["prepared"])
            build(client, new_id)
            sources = client.post(
                f"/api/v1/analyses/{new_id}/search", json={"query": "Boreal"}
            ).json()["sources"]
            assert all("ALPHA" not in source["excerpt"] for source in sources)
        assert not (settings.data_dir / "indexes" / old_id).exists()


def test_delete_removes_persisted_index(fixture):
    settings, root, model = fixture
    write_pdf(root / "a.pdf", ["Atlas"])
    with TestClient(app_for(settings, model)) as client:
        analysis_id = prepare(client, root)
        build(client, analysis_id)
        client.delete(f"/api/v1/analyses/{analysis_id}")
        assert not (settings.data_dir / "indexes" / analysis_id).exists()
        assert (
            client.post(
                f"/api/v1/analyses/{analysis_id}/search", json={"query": "Atlas"}
            ).status_code
            == 410
        )


def test_incompatible_configuration_demotes_index_on_restart(fixture):
    settings, root, model = fixture
    write_pdf(root / "a.pdf", ["Atlas"])
    with TestClient(app_for(settings, model)) as client:
        analysis_id = prepare(client, root)
        build(client, analysis_id)
    updated = settings.model_copy(update={"chunk_size": 256})
    with TestClient(app_for(updated, model)) as client:
        state = client.get("/api/v1/analyses/current").json()["analysis"]
        assert state["status"] == "prepared"
        assert state["error"]
        assert not (settings.data_dir / "indexes" / analysis_id).exists()


def test_corrupt_index_is_not_served_and_can_be_rebuilt(fixture):
    settings, root, model = fixture
    write_pdf(root / "a.pdf", ["Atlas"])
    with TestClient(app_for(settings, model)) as client:
        analysis_id = prepare(client, root)
        build(client, analysis_id)
        (settings.data_dir / "indexes" / analysis_id / "docstore.json").write_text("{}")
        response = client.post(f"/api/v1/analyses/{analysis_id}/search", json={"query": "Atlas"})
        assert response.status_code == 409
        assert client.get("/api/v1/analyses/current").json()["analysis"]["status"] == "prepared"
        build(client, analysis_id)


def test_search_rejects_results_after_folder_change(fixture, monkeypatch):
    settings, root, model = fixture
    write_pdf(root / "A" / "a.pdf", ["Atlas"])
    write_pdf(root / "B" / "b.pdf", ["Boreal"])
    started, release = threading.Event(), threading.Event()
    original = WordEmbedding._get_query_embedding

    def slow_query(self, query):
        started.set()
        assert release.wait(10)
        return original(self, query)

    with TestClient(app_for(settings, model)) as client:
        old_id = prepare(client, root / "A")
        build(client, old_id)
        monkeypatch.setattr(WordEmbedding, "_get_query_embedding", slow_query)
        with ThreadPoolExecutor() as pool:
            future = pool.submit(
                client.post, f"/api/v1/analyses/{old_id}/search", json={"query": "Atlas"}
            )
            try:
                assert started.wait(5)
                client.post("/api/v1/analyses", json={"directory_path": str(root / "B")})
            finally:
                release.set()
            assert future.result(5).status_code == 410


def test_interrupted_index_preserves_extracted_pages(fixture):
    settings, root, model = fixture
    write_pdf(root / "a.pdf", ["Atlas"])
    app = app_for(settings, model)
    with TestClient(app) as client:
        analysis_id = prepare(client, root)
    app.state.repository.begin_index(UUID(analysis_id))
    with TestClient(app_for(settings, model)) as client:
        state = client.get("/api/v1/analyses/current").json()["analysis"]
        assert state["status"] == "prepared"
        assert state["text_page_count"] == 1
        assert "interrumpió" in state["error"]
        build(client, analysis_id)


def test_exhausted_credit_is_not_retried_and_does_not_lose_text(fixture, monkeypatch):
    settings, root, model = fixture
    write_pdf(root / "a.pdf", ["Atlas"])
    response = httpx.Response(
        429, request=httpx.Request("POST", "https://api.openai.com/v1/embeddings")
    )

    def fail(self, text):
        raise RateLimitError(
            "Do not expose provider messages",
            response=response,
            body={
                "code": "credit_balance_exhausted",
                "type": "insufficient_quota",
            },
        )

    monkeypatch.setattr(WordEmbedding, "_get_text_embedding", fail)
    app = app_for(settings, model)
    with TestClient(app) as client:
        analysis_id = prepare(client, root)
        client.post(f"/api/v1/analyses/{analysis_id}/index")
        state = wait_for(client, analysis_id, ["prepared"])
        assert "saldo" in state["error"]
        assert "Do not expose" not in state["error"]
        assert state["text_page_count"] == 1
        assert len(app.state.repository.pages(UUID(analysis_id))) == 1
        assert len(model._batch_sizes) == 1


def test_transient_rate_limit_retries_then_succeeds(fixture, monkeypatch):
    settings, root, model = fixture
    write_pdf(root / "a.pdf", ["Atlas"])
    response = httpx.Response(
        429, request=httpx.Request("POST", "https://api.openai.com/v1/embeddings")
    )
    original = WordEmbedding._get_text_embedding
    calls = []

    def transient(self, text):
        calls.append(text)
        if len(calls) == 1:
            raise RateLimitError(
                "Temporary limit", response=response, body={"code": "rate_limit_exceeded"}
            )
        return original(self, text)

    monkeypatch.setattr(WordEmbedding, "_get_text_embedding", transient)
    with TestClient(app_for(settings, model)) as client:
        analysis_id = prepare(client, root)
        build(client, analysis_id)
        assert len(calls) == 2
