"""Load everything a first question needs before the first user asks it.

Measured cold costs on the dev machine (RTX 4050, torch CPU): embedding model
load 24 s, BM25 and Qdrant first search 2 s, topic examples 2.3 s, Ollama model
load 21 s plus a slow first prompt evaluation (30 s for 1.7k tokens; 0.9 s
afterwards). Without this the first answer after a restart took ~75 s.

Runs in a background thread from the app lifespan; ``/health`` reports
``ready`` once it has finished (errors are logged, not raised: a warm-up
failure must not stop the API).
"""
from __future__ import annotations

import threading
import time
from typing import Dict

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_state: Dict[str, object] = {"ready": False, "seconds": None}
_lock = threading.Lock()

# A real-sized question, so the LLM's first full prompt evaluation happens here.
_PROBE = "Người lao động đơn phương chấm dứt hợp đồng lao động phải báo trước bao nhiêu ngày?"


def is_ready() -> bool:
    return bool(_state["ready"])


def _step(name: str, fn) -> None:
    start = time.perf_counter()
    try:
        fn()
        logger.info("Warm-up %s: %.1f s", name, time.perf_counter() - start)
    except Exception:
        logger.exception("Warm-up %s failed", name)


def run_warmup() -> None:
    """Load models and caches, then mark the API ready. Safe to call twice."""
    with _lock:
        if _state["ready"]:
            return
        start = time.perf_counter()
        from app.services import rag
        from app.services.articles import get_catalog
        from app.services.embeddings import embed_query
        from app.services.hybrid_search import hybrid_search
        from app.services.query_normalize import normalize_query
        from app.services.role_guide import detect_topics

        _step("embedding model", lambda: embed_query(_PROBE))
        _step("search", lambda: hybrid_search(_PROBE, top_k=settings.top_k))
        _step("article catalog", get_catalog)
        _step("diacritics model", lambda: normalize_query("nguoi lao dong nghi viec"))
        _step("topic examples", lambda: detect_topics(_PROBE))
        # Gemini calls cost quota; only the local model is worth loading early.
        if settings.llm_provider.lower() == "ollama":
            _step("LLM", lambda: rag.ask(_PROBE))
        _state.update(ready=True, seconds=round(time.perf_counter() - start, 1))
        logger.info("Warm-up done in %s s", _state["seconds"])
