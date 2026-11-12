from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from langchain_core.documents import Document

from app.core.config import settings
from app.services.bm25_store import search as bm25_search
from app.services.embeddings import embed_query
from app.services.query_normalize import normalize_query
from app.services.reranker import rerank, reranker_enabled
from app.services.vectorstore import similarity_search


def _rrf_score(rank: int, k: int) -> float:
    return 1.0 / (k + rank)


def reciprocal_rank_fusion(
    ranked_lists: List[List[Document]],
    k: Optional[int] = None,
) -> List[Tuple[Document, float]]:
    """Fuse multiple ranked lists with RRF. Returns (Document, score) sorted desc."""
    k = k or settings.rrf_k
    score_map: Dict[str, float] = {}
    doc_map: Dict[str, Document] = {}

    for ranked in ranked_lists:
        for rank, doc in enumerate(ranked, start=1):
            key = doc.page_content
            score_map[key] = score_map.get(key, 0.0) + _rrf_score(rank, k)
            doc_map[key] = doc

    fused = sorted(score_map.items(), key=lambda x: x[1], reverse=True)
    return [(doc_map[key], score) for key, score in fused]


def hybrid_search(
    query: str,
    top_k: Optional[int] = None,
    filter_metadata: Optional[Dict[str, Any]] = None,
    min_score: Optional[float] = None,
) -> List[Tuple[Document, float]]:
    """Hybrid Search = Vector (Qdrant) + Keyword (BM25) + RRF fusion.

    Returns [] when no chunk clears ``min_score`` (default
    ``settings.vector_min_score``). BM25 cannot
    gate relevance on its own: common words give every question some hits.
    The query is first written the way the law is (abbreviations spelled out,
    diacritics restored when typed without any; see query_normalize).
    """
    top_k = top_k or settings.top_k
    query = normalize_query(query)
    use_rerank = reranker_enabled()
    per_branch = max(top_k * 2, settings.rerank_candidates) if use_rerank else top_k * 2

    query_vec = embed_query(query)
    vector_hits = similarity_search(
        query_vec,
        top_k=per_branch,
        filter_metadata=filter_metadata,
        score_threshold=(settings.vector_min_score if min_score is None else min_score) or None,
    )
    if not vector_hits:
        return []
    bm25_hits = bm25_search(query, top_k=per_branch, filter_metadata=filter_metadata)

    fused = reciprocal_rank_fusion(
        [[d for d, _ in vector_hits], [d for d, _ in bm25_hits]],
    )
    if use_rerank:
        candidates = [d for d, _ in fused[: settings.rerank_candidates]]
        fused = rerank(query, candidates)
    return _cap_per_article(fused, top_k, settings.max_chunks_per_article)


def _cap_per_article(
    ranked: List[Tuple[Document, float]], top_k: int, cap: int
) -> List[Tuple[Document, float]]:
    """Keep at most ``cap`` chunks of one Điều in the top-k (0 = no cap).

    Long articles are split into several chunks that all match well; without a
    cap they fill the top-k and push out other articles a question needs.
    Chunks over the cap only return if there is room left at the end.
    """
    if cap <= 0:
        return ranked[:top_k]
    kept, spill, per_article = [], [], {}
    for doc, score in ranked:
        art = doc.metadata.get("dieu") or doc.page_content
        if per_article.get(art, 0) < cap:
            per_article[art] = per_article.get(art, 0) + 1
            kept.append((doc, score))
        else:
            spill.append((doc, score))
        if len(kept) == top_k:
            break
    return (kept + spill)[:top_k]
