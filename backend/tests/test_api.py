"""HTTP endpoints with a small in-memory corpus and no LLM."""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app.api.routes import chat as chat_route
from app.core.config import settings
from app.main import app
from app.services import rag


@pytest.fixture
def client(monkeypatch, small_corpus):
    monkeypatch.setattr("app.services.articles.get_corpus", lambda: small_corpus)
    monkeypatch.setattr(chat_route, "get_collection_stats", lambda: {"total_chunks": len(small_corpus)})
    monkeypatch.setattr(settings, "rate_limit_per_minute", 0)
    monkeypatch.setattr(rag, "get_llm", lambda: (_ for _ in ()).throw(AssertionError("no LLM")))
    # No lifespan: nothing is ingested or loaded.
    return TestClient(app)


def test_article_index(client):
    r = client.get("/api/v1/articles")
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 3 and body["missing"] == [3]
    assert [c["numeral"] for c in body["chapters"]] == ["I", "II"]
    assert body["chapters"][0]["articles"][1] == {
        "number": 2, "title": "Nghĩa vụ của người sử dụng lao động", "audience": "employer",
    }
    assert "text" not in body["chapters"][0]["articles"][0]


def test_article_detail(client):
    r = client.get("/api/v1/articles/2")
    assert r.status_code == 200
    body = r.json()
    assert body["chapter"] == "I" and body["chapter_title"] == "Những quy định chung"
    assert body["text"].endswith("3. Trả lương đúng hạn.")


def test_missing_article_is_404_with_reason(client):
    r = client.get("/api/v1/articles/3")
    assert r.status_code == 404
    assert "bản scan thiếu trang" in r.json()["detail"]
    assert client.get("/api/v1/articles/999").status_code == 404


def test_chat_article_lookup(client):
    r = client.post("/api/v1/chat", json={"question": "Điều 4 nói gì?"})
    assert r.status_code == 200
    body = r.json()
    assert body["mode"] == "article"
    assert body["sources"][0]["dieu"] == "4"


def test_chat_rejects_unknown_audience(client):
    r = client.post("/api/v1/chat", json={"question": "Điều 4", "audience": "lawyer"})
    assert r.status_code == 422


def test_chat_accepts_requests_without_new_fields(client):
    # Old frontends send top_k and no audience.
    r = client.post("/api/v1/chat", json={"question": "Điều 1", "top_k": 5})
    assert r.status_code == 200 and r.json()["mode"] == "article"


def test_stream_sends_mode_first(client):
    with client.stream("POST", "/api/v1/chat/stream", json={"question": "xem điều 2"}) as r:
        raw = "".join(r.iter_text())
    events = [blk.split("\n") for blk in raw.strip().split("\n\n")]
    names = [e[0].removeprefix("event: ") for e in events]
    assert names[0] == "mode" and names[-1] == "done"
    assert json.loads(events[0][1].removeprefix("data: ")) == "article"
    sources = json.loads(next(e for e in events if e[0] == "event: sources")[1].removeprefix("data: "))
    assert sources[0]["dieu"] == "2"
    assert names[-3:] == ["sources", "guide", "done"]
    assert json.loads(events[-2][1].removeprefix("data: ")) is None


def test_empty_catalog_is_503(client, monkeypatch):
    monkeypatch.setattr("app.services.articles.get_corpus", lambda: [])
    assert client.get("/api/v1/articles").status_code == 503
    assert client.get("/api/v1/articles/35").status_code == 503


def test_stream_reports_llm_refusal(client, monkeypatch):
    from langchain_core.documents import Document
    from langchain_core.messages import AIMessage
    from langchain_core.runnables import RunnableLambda

    doc = Document(page_content="Điều 1. Quyền", metadata={"source": "x.pdf", "dieu": "1"})
    monkeypatch.setattr(rag, "hybrid_search", lambda *a, **k: [(doc, 0.5)])
    monkeypatch.setattr(rag, "get_llm", lambda: RunnableLambda(lambda _: AIMessage(content=rag.REFUSAL_ANSWER)))
    with client.stream("POST", "/api/v1/chat/stream", json={"question": "Visa Schengen?"}) as r:
        raw = "".join(r.iter_text())
    events = [blk.split("\n") for blk in raw.strip().split("\n\n")]
    pairs = [(e[0].removeprefix("event: "), e[1].removeprefix("data: ")) for e in events]
    modes = [json.loads(d) for n, d in pairs if n == "mode"]
    assert modes == ["rag", "refusal"]
    assert ("sources", "[]") in pairs and ("guide", "null") in pairs
    # Same answer from the non-streaming endpoint.
    assert client.post("/api/v1/chat", json={"question": "Visa Schengen?"}).json()["mode"] == "refusal"


def test_stream_stops_a_looping_answer(client, monkeypatch):
    from langchain_core.documents import Document
    from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
    from langchain_core.messages import AIMessage

    loop = "Theo Điều 1 [1], người lao động có quyền được làm việc theo hợp đồng. " * 400
    doc = Document(page_content="Điều 1. Quyền", metadata={"source": "x.pdf", "dieu": "1"})
    monkeypatch.setattr(rag, "hybrid_search", lambda *a, **k: [(doc, 0.5)])
    monkeypatch.setattr(rag, "get_llm", lambda: GenericFakeChatModel(messages=iter([AIMessage(content=loop)])))
    with client.stream("POST", "/api/v1/chat/stream", json={"question": "Tôi có quyền gì?"}) as r:
        raw = "".join(r.iter_text())
    tokens = [json.loads(b.split("\ndata: ", 1)[1]) for b in raw.split("\n\n") if b.startswith("event: token")]
    text = "".join(tokens)
    assert len(text) < len(loop) // 10 and raw.rstrip().endswith('event: done\ndata: {}')


def test_health_reports_warmup(client, monkeypatch):
    from app.services import warmup

    monkeypatch.setattr(settings, "warmup_on_start", True)
    monkeypatch.setitem(warmup._state, "ready", False)
    assert client.get("/api/v1/health").json()["ready"] is False
    monkeypatch.setitem(warmup._state, "ready", True)
    assert client.get("/api/v1/health").json()["ready"] is True
