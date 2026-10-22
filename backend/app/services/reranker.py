from __future__ import annotations

from functools import lru_cache
from typing import List, Tuple

from langchain_core.documents import Document

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


def reranker_enabled() -> bool:
    return settings.rerank_provider.lower() not in ("", "none", "off")


@lru_cache(maxsize=1)
def _get_cross_encoder():
    from sentence_transformers import CrossEncoder

    logger.info("Loading reranker: %s", settings.rerank_model)
    return CrossEncoder(settings.rerank_model, device=settings.hf_device, max_length=512)


def rerank(query: str, docs: List[Document]) -> List[Tuple[Document, float]]:
    """Score (query, chunk) pairs with a cross-encoder. Returns pairs sorted desc."""
    if not docs:
        return []
    provider = settings.rerank_provider.lower()
    if provider != "local":
        raise ValueError(f"Unknown rerank provider '{settings.rerank_provider}'")
    scores = _get_cross_encoder().predict(
        [(query, d.page_content) for d in docs],
        batch_size=16,
        show_progress_bar=False,
    )
    ranked = sorted(zip(docs, (float(s) for s in scores)), key=lambda x: x[1], reverse=True)
    return ranked
