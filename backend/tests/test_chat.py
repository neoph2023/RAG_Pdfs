import json
import threading
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from llama_index.core.base.llms.types import ChatMessage
from llama_index.core.base.llms.types import ChatResponse as LLMResponse
from openai import AuthenticationError
from scripts.create_demo_pdfs import write_pdf
from test_indexing import build, prepare
from test_indexing import fixture as fixture

from app.main import create_app
from app.services.chat import NO_EVIDENCE


class EvidenceLLM:
    def __init__(self):
        self.calls = []
        self.mode = "valid"
        self.block = None

    def chat(self, messages, **kwargs):
        payload = json.loads(messages[-1].content)
        self.calls.append((payload, kwargs))
        if self.block:
            self.block()
        if "response_format" not in kwargs:
            text = "Atlas entrega diciembre"
        else:
            sources = payload["fragments"]
            source = sources[0]
            text = json.dumps(
                {
                    "answer": source["text"],
                    "citations": [source["id"]],
                    "grounded": True,
                }
            )
            if self.mode == "no_evidence":
                text = json.dumps({"answer": "inventado", "citations": [], "grounded": False})
            elif self.mode == "unknown_source":
                text = json.dumps(
                    {"answer": "inventado", "citations": ["other-analysis"], "grounded": True}
                )
            elif self.mode == "invalid":
                text = "not json"
        return LLMResponse(message=ChatMessage(role="assistant", content=text))


def chat_app(settings, embedding, llm):
    return create_app(
        settings, embedding_factory=lambda: embedding, tokenizer=str.split, llm_factory=lambda: llm
    )


def conversation(client, analysis_id):
    response = client.get(f"/api/v1/analyses/{analysis_id}/messages")
    assert response.status_code == 200, response.text
    return response.json()


def question(client, analysis_id, message="Atlas entrega", **updates):
    return {
        "message": message,
        "client_message_id": str(uuid4()),
        "conversation_id": conversation(client, analysis_id)["conversation_id"],
        **updates,
    }


def ask(client, analysis_id, body):
    return client.post(f"/api/v1/analyses/{analysis_id}/messages", json=body)


def test_chat_followup_sources_history_and_idempotency(fixture):
    settings, root, embedding = fixture
    llm = EvidenceLLM()
    write_pdf(root / "atlas.pdf", ["Atlas tiene cuatro personas.", "Atlas entrega diciembre."])
    with TestClient(chat_app(settings, embedding, llm)) as client:
        analysis_id = prepare(client, root)
        assert ask(client, analysis_id, question(client, analysis_id)).status_code == 409
        build(client, analysis_id)
        body = question(client, analysis_id)
        response = ask(client, analysis_id, body)
        assert response.status_code == 200, response.text
        result = response.json()
        source = result["assistant_message"]["sources"][0]
        assert source["relative_path"] == "atlas.pdf" and source["page_number"] in (1, 2)
        assert source["excerpt"] in result["assistant_message"]["content"]
        count = len(llm.calls), len(embedding._queries)
        assert ask(client, analysis_id, body).json() == result
        assert count == (len(llm.calls), len(embedding._queries))
        conflict = ask(client, analysis_id, body | {"message": "Otra pregunta"})
        assert conflict.status_code == 409
        followup = ask(client, analysis_id, question(client, analysis_id, "¿Y cuándo?"))
        assert followup.status_code == 200, followup.text
        assert llm.calls[1][0]["history"][0]["content"] == body["message"]
        assert embedding._queries[-1] == "Atlas entrega diciembre"
        messages = conversation(client, analysis_id)
        assert messages["total"] == 4
        assert [m["role"] for m in messages["items"]] == ["user", "assistant"] * 2
        assert "test-secret-never-persist" not in json.dumps(messages)
        partial = client.get(f"/api/v1/analyses/{analysis_id}/messages?offset=2&limit=2").json()
        assert partial["items"] == messages["items"][:2]


def test_chat_survives_restart_and_reset_preserves_index(fixture):
    settings, root, embedding = fixture
    llm = EvidenceLLM()
    write_pdf(root / "a.pdf", ["Atlas entrega diciembre."])
    with TestClient(chat_app(settings, embedding, llm)) as client:
        analysis_id = prepare(client, root)
        build(client, analysis_id)
        body = question(client, analysis_id)
        assert ask(client, analysis_id, body).status_code == 200
    count = len(llm.calls), len(embedding._texts)
    with TestClient(chat_app(settings, embedding, llm)) as client:
        assert conversation(client, analysis_id)["total"] == 2
        assert ask(client, analysis_id, body).status_code == 200
        assert count == (len(llm.calls), len(embedding._texts))
        reset = client.request(
            "DELETE",
            f"/api/v1/analyses/{analysis_id}/messages",
            json={"conversation_id": body["conversation_id"]},
        )
        assert reset.status_code == 200 and reset.json()["total"] == 0
        assert reset.json()["conversation_id"] != body["conversation_id"]
        assert ask(client, analysis_id, body).json()["error"]["code"] == "conversation_reset"
        assert client.get(f"/api/v1/analyses/{analysis_id}").json()["status"] == "ready"
        assert ask(client, analysis_id, question(client, analysis_id)).status_code == 200
        assert llm.calls[-1][0]["history"] == []


@pytest.mark.parametrize(
    "mode,expected", [("no_evidence", 200), ("unknown_source", 502), ("invalid", 502)]
)
def test_unverified_answers_are_not_saved(fixture, mode, expected):
    settings, root, embedding = fixture
    llm = EvidenceLLM()
    llm.mode = mode
    write_pdf(root / "a.pdf", ["Atlas"])
    with TestClient(chat_app(settings, embedding, llm)) as client:
        analysis_id = prepare(client, root)
        build(client, analysis_id)
        body = question(client, analysis_id)
        response = ask(client, analysis_id, body)
        assert response.status_code == expected
        if mode == "no_evidence":
            answer = response.json()["assistant_message"]
            assert answer["content"] == NO_EVIDENCE and answer["sources"] == []
        else:
            assert conversation(client, analysis_id)["total"] == 0
            llm.mode = "valid"
            assert ask(client, analysis_id, body).status_code == 200


def test_provider_failure_does_not_save_partial_turn_and_can_retry(fixture):
    settings, root, embedding = fixture
    llm = EvidenceLLM()
    write_pdf(root / "a.pdf", ["Atlas"])

    def fail():
        raise AuthenticationError(
            "test-secret-never-persist",
            body=None,
            response=httpx.Response(
                401, request=httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
            ),
        )

    with TestClient(chat_app(settings, embedding, llm)) as client:
        analysis_id = prepare(client, root)
        build(client, analysis_id)
        body = question(client, analysis_id)
        llm.block = fail
        response = ask(client, analysis_id, body)
        assert response.status_code == 503
        assert "test-secret-never-persist" not in response.text
        assert conversation(client, analysis_id)["total"] == 0
        llm.block = None
        assert ask(client, analysis_id, body).status_code == 200


@pytest.mark.parametrize("operation", ["reset", "replace", "delete"])
def test_busy_and_late_answers_cannot_cross_conversations(fixture, operation):
    settings, root, embedding = fixture
    llm = EvidenceLLM()
    write_pdf(root / "A" / "a.pdf", ["ALPHA Atlas"])
    write_pdf(root / "B" / "b.pdf", ["Boreal verde"])
    started, release = threading.Event(), threading.Event()

    def block():
        started.set()
        assert release.wait(10)

    with TestClient(chat_app(settings, embedding, llm)) as client, ThreadPoolExecutor() as pool:
        analysis_id = prepare(client, root / "A")
        build(client, analysis_id)
        body = question(client, analysis_id)
        llm.block = block
        pending = pool.submit(ask, client, analysis_id, body)
        try:
            assert started.wait(5)
            assert client.get("/api/v1/health").status_code == 200
            assert ask(client, analysis_id, body).json()["error"]["code"] == "chat_busy"
            if operation == "reset":
                response = client.request(
                    "DELETE",
                    f"/api/v1/analyses/{analysis_id}/messages",
                    json={"conversation_id": body["conversation_id"]},
                )
                assert response.status_code == 200
                # The old network call still occupies the worker; no overlapping model call.
                assert ask(client, analysis_id, question(client, analysis_id)).status_code == 409
            elif operation == "replace":
                new_id = prepare(client, root / "B")
            else:
                client.delete(f"/api/v1/analyses/{analysis_id}")
        finally:
            release.set()
        assert pending.result().status_code == (409 if operation == "reset" else 410)
        llm.block = None
        if operation == "replace":
            build(client, new_id)
            assert conversation(client, new_id)["total"] == 0
            result = ask(client, new_id, question(client, new_id, "Boreal verde")).json()
            assert "ALPHA" not in json.dumps(result)
            assert llm.calls[-1][0]["history"] == []
        elif operation == "reset":
            assert conversation(client, analysis_id)["total"] == 0
            assert ask(client, analysis_id, question(client, analysis_id)).status_code == 200
        else:
            assert client.get(f"/api/v1/analyses/{analysis_id}/messages").status_code == 410
        assert (root / "A" / "a.pdf").is_file()


def test_token_budgets_and_validation(fixture):
    settings, root, embedding = fixture
    settings = settings.model_copy(
        update={"chat_question_tokens": 32, "chat_history_tokens": 64, "chat_context_tokens": 128}
    )
    llm = EvidenceLLM()
    write_pdf(root / "a.pdf", ["Atlas entrega diciembre personas. " * 100])
    app = chat_app(settings, embedding, llm)
    with TestClient(app) as client:
        analysis_id = prepare(client, root)
        build(client, analysis_id)
        for message in ("", "x" * 2001, "word " * 40):
            assert (
                ask(client, analysis_id, question(client, analysis_id, message)).status_code == 422
            )
        for _ in range(3):
            assert ask(client, analysis_id, question(client, analysis_id)).status_code == 200
        service = app.state.chat
        assert (
            service._tokens(
                json.dumps(
                    [{"role": m.role, "content": m.content} for m in service._history(analysis_id)],
                    ensure_ascii=False,
                )
            )
            <= 64
        )
        fragments = llm.calls[-1][0]["fragments"]
        assert len(str.split(json.dumps(fragments, ensure_ascii=False))) <= 128
        assert len(fragments) < 5


def test_pending_request_can_retry_after_restart(fixture):
    settings, root, embedding = fixture
    llm = EvidenceLLM()
    write_pdf(root / "a.pdf", ["Atlas"])
    app = chat_app(settings, embedding, llm)
    with TestClient(app) as client:
        analysis_id = prepare(client, root)
        build(client, analysis_id)
        body = question(client, analysis_id)
        from app.schemas.chat import ChatRequest

        app.state.chat_repository.claim(analysis_id, ChatRequest.model_validate(body))
    with TestClient(chat_app(settings, embedding, llm)) as client:
        assert ask(client, analysis_id, body).status_code == 200
