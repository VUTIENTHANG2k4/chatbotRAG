from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from langchain_core.documents import Document
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from app.api.routes import chat as chat_route
from app.core.config import settings
from app.main import app
from app.services import answer_cache, rag

DOC = Document(page_content="Điều 35. Quyền đơn phương", metadata={"source": "x.pdf", "dieu": "35"})
ANSWER = "**Quy định áp dụng:** Điều 35 [1]. Người lao động báo trước 45 ngày."


@pytest.fixture
def counted(monkeypatch):
    calls = []

    def fake_llm(_):
        calls.append(1)
        return AIMessage(content=ANSWER)

    monkeypatch.setattr(rag, "hybrid_search", lambda *a, **k: [(DOC, 0.5)])
    monkeypatch.setattr(rag, "get_llm", lambda: RunnableLambda(fake_llm))
    monkeypatch.setattr("app.services.articles.get_corpus", lambda: [])
    return calls


def test_same_question_is_answered_from_cache(counted):
    first = rag.ask("Nghỉ việc phải báo trước bao lâu?")
    again = rag.ask("nghỉ việc phải báo trước bao lâu")
    assert counted == [1]
    assert again["answer"] == first["answer"] and again["sources"] == first["sources"]


def test_role_and_follow_up_are_not_mixed(counted):
    rag.ask("Nghỉ việc phải báo trước bao lâu?")
    rag.ask("Nghỉ việc phải báo trước bao lâu?", audience="worker")
    history = [{"role": "user", "content": "Thử việc bao lâu?"}, {"role": "assistant", "content": "…"}]
    rag.ask("Nghỉ việc phải báo trước bao lâu?", chat_history=history)
    rag.ask("Nghỉ việc phải báo trước bao lâu?", chat_history=history)
    assert len(counted) == 4  # other role: new answer; follow-ups: never cached


def test_cache_can_be_turned_off(counted, monkeypatch):
    monkeypatch.setattr(settings, "answer_cache_size", 0)
    rag.ask("Nghỉ việc phải báo trước bao lâu?")
    rag.ask("Nghỉ việc phải báo trước bao lâu?")
    assert len(counted) == 2


def test_oldest_entry_is_dropped(monkeypatch):
    monkeypatch.setattr(settings, "answer_cache_size", 2)
    for i in range(3):
        answer_cache.put(("q", i), {"answer": str(i)})
    assert answer_cache.get(("q", 0)) is None and answer_cache.get(("q", 2))["answer"] == "2"


def test_looping_answer_is_not_stored(monkeypatch):
    loop = "Theo Điều 35 [1], người lao động có quyền nghỉ việc khi không được trả đủ lương đúng hạn. " * 20
    monkeypatch.setattr(rag, "hybrid_search", lambda *a, **k: [(DOC, 0.5)])
    monkeypatch.setattr(rag, "get_llm", lambda: RunnableLambda(lambda _: AIMessage(content=loop)))
    monkeypatch.setattr("app.services.articles.get_corpus", lambda: [])
    rag.ask("Nợ lương thì sao?")
    key = rag.cache_key("Nợ lương thì sao?", settings.top_k, None, None, None)
    assert answer_cache.get(key) is None


def test_stream_stores_and_reuses_answer(monkeypatch, small_corpus):
    calls = []

    def model():
        calls.append(1)
        return GenericFakeChatModel(messages=iter([AIMessage(content=ANSWER)]))

    monkeypatch.setattr("app.services.articles.get_corpus", lambda: small_corpus)
    monkeypatch.setattr(chat_route, "get_collection_stats", lambda: {"total_chunks": 3})
    monkeypatch.setattr(settings, "rate_limit_per_minute", 0)
    monkeypatch.setattr(rag, "hybrid_search", lambda *a, **k: [(DOC, 0.5)])
    monkeypatch.setattr(rag, "get_llm", model)
    client = TestClient(app)

    def stream():
        with client.stream("POST", "/api/v1/chat/stream", json={"question": "Báo trước bao lâu?"}) as r:
            raw = "".join(r.iter_text())
        return "".join(json.loads(b.split("\ndata: ", 1)[1]) for b in raw.split("\n\n") if b.startswith("event: token"))

    assert stream() == ANSWER
    assert stream() == ANSWER
    assert calls == [1]
