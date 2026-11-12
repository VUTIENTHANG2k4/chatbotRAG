from __future__ import annotations

from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., max_length=8000)


class Source(BaseModel):
    label: str
    source: str
    title: str = ""
    doc_type: str = ""
    year: Optional[str] = None
    page: Optional[int] = None
    chunk_index: Optional[int] = None
    snippet: str
    rrf_score: float
    # Article number of the chunk as indexed (may carry a letter, e.g. "35a").
    dieu: Optional[str] = None
    # Article the UI can open in the catalog: set only for whole-numbered
    # articles of the indexed code, never for another document's "Điều 5".
    article: Optional[int] = None


class GuideItem(BaseModel):
    text: str
    dieu: Optional[int] = None


class Guide(BaseModel):
    """Fixed card shown under the answer for the chosen role (no LLM)."""
    key: str
    title: str
    items: List[GuideItem]
    # Information that is not from the indexed law.
    note: Optional[str] = None


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    chat_history: List[ChatMessage] = Field(default_factory=list, max_length=20)
    # None = server default (TOP_K), so retrieval depth is set in one place.
    top_k: Optional[int] = Field(default=None, ge=1, le=20)
    filter_doc_type: Optional[str] = Field(
        default=None,
        max_length=100,
        description="Lọc theo loại văn bản, ví dụ: Bộ luật, Nghị định, Thông tư",
    )
    filter_year: Optional[str] = Field(
        default=None,
        max_length=10,
        description="Lọc theo năm văn bản, ví dụ: 2019, 2020",
    )
    # Who is asking; changes tone and focus of the answer and adds the articles
    # and the guide card that role needs (see services/role_guide.py).
    audience: Optional[Literal["worker", "employer"]] = None


class ChatResponse(BaseModel):
    answer: str
    sources: List[Source]
    query: str
    # rag = generated answer; article = whole article text, no LLM;
    # refusal = no relevant chunk, no LLM.
    mode: Literal["rag", "article", "refusal"] = "rag"
    guide: Optional[Guide] = None


class HealthResponse(BaseModel):
    status: str
    app_name: str
    app_version: str
    llm_provider: str
    embed_provider: str
    total_chunks: int
    # False while models and caches load at startup (services/warmup.py).
    ready: bool = True
