from __future__ import annotations

from typing import List, Literal

from pydantic import BaseModel

Audience = Literal["worker", "employer", "general"]


class ArticleSummary(BaseModel):
    number: int
    title: str
    audience: Audience


class ChapterOut(BaseModel):
    numeral: str
    title: str
    articles: List[ArticleSummary]


class ArticleIndex(BaseModel):
    source: str
    total: int
    chapters: List[ChapterOut]
    # Article numbers absent from the indexed copy (e.g. pages missing in a scan).
    missing: List[int]


class ArticleOut(BaseModel):
    number: int
    title: str
    text: str
    source: str
    pages: List[int]
    chapter: str | None
    chapter_title: str | None
    audience: Audience
