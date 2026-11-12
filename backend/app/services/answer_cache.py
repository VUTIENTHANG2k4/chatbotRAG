"""Remember finished answers to first-turn questions.

The same question (after normalization), role, depth and filters on the same
index and model gets the stored answer back instantly instead of another
5-13 s generation. Follow-ups are never cached: their answer depends on the
conversation. Answers cut short (loop, timeout) and errors are never stored.
"""
from __future__ import annotations

import threading
from collections import OrderedDict
from typing import Any, Dict, Optional, Tuple

from app.core.config import settings
from app.services.bm25_store import corpus_key, get_corpus
from app.services.query_normalize import normalize_query

_lock = threading.Lock()
_entries: "OrderedDict[Tuple[Any, ...], Dict[str, Any]]" = OrderedDict()


def _model_name() -> str:
    provider = settings.llm_provider.lower()
    return f"{provider}:{settings.gemini_model if provider == 'gemini' else settings.ollama_model}"


def make_key(
    question: str,
    audience: Optional[str],
    top_k: int,
    filter_metadata: Optional[Dict[str, Any]],
) -> Tuple[Any, ...]:
    text = " ".join(normalize_query(question).lower().split()).rstrip("?.! ")
    filters = tuple(sorted((filter_metadata or {}).items()))
    return (text, audience, top_k, filters, corpus_key(get_corpus()), _model_name())


def get(key: Tuple[Any, ...]) -> Optional[Dict[str, Any]]:
    if settings.answer_cache_size <= 0:
        return None
    with _lock:
        hit = _entries.get(key)
        if hit is not None:
            _entries.move_to_end(key)
        return dict(hit) if hit is not None else None


def put(key: Tuple[Any, ...], result: Dict[str, Any]) -> None:
    if settings.answer_cache_size <= 0:
        return
    with _lock:
        _entries[key] = dict(result)
        _entries.move_to_end(key)
        while len(_entries) > settings.answer_cache_size:
            _entries.popitem(last=False)


def clear() -> None:
    with _lock:
        _entries.clear()
