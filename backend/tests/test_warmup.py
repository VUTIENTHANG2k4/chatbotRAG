from __future__ import annotations

from app.core.config import settings
from app.services import llm, warmup


def test_warmup_loads_everything_once(monkeypatch):
    calls = []
    monkeypatch.setitem(warmup._state, "ready", False)
    monkeypatch.setattr("app.services.embeddings.embed_query", lambda q: calls.append("embed"))
    monkeypatch.setattr("app.services.hybrid_search.hybrid_search", lambda q, top_k: calls.append("search"))
    monkeypatch.setattr("app.services.articles.get_catalog", lambda: calls.append("catalog"))
    monkeypatch.setattr("app.services.query_normalize.normalize_query", lambda q: calls.append("normalize"))
    monkeypatch.setattr("app.services.role_guide.detect_topics", lambda q: calls.append("topics"))
    monkeypatch.setattr("app.services.rag.ask", lambda q: calls.append("llm"))
    monkeypatch.setattr(settings, "llm_provider", "ollama")
    warmup.run_warmup()
    assert calls == ["embed", "search", "catalog", "normalize", "topics", "llm"]
    assert warmup.is_ready()
    warmup.run_warmup()
    assert len(calls) == 6


def test_warmup_failure_still_marks_ready(monkeypatch):
    monkeypatch.setitem(warmup._state, "ready", False)

    def boom(*a, **k):
        raise RuntimeError("no model")

    for name in ("app.services.embeddings.embed_query", "app.services.hybrid_search.hybrid_search",
                 "app.services.articles.get_catalog", "app.services.query_normalize.normalize_query",
                 "app.services.role_guide.detect_topics"):
        monkeypatch.setattr(name, boom)
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    warmup.run_warmup()
    assert warmup.is_ready()


def test_ollama_gets_output_cap_and_keep_alive():
    llm._build_ollama.cache_clear()
    model = llm._build_ollama()
    assert model.num_predict == settings.llm_max_tokens
    assert model.keep_alive == settings.ollama_keep_alive
    assert model.num_ctx == settings.ollama_num_ctx
    llm._build_ollama.cache_clear()
