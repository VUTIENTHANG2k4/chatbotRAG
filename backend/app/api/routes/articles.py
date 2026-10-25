from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.schemas.article import ArticleIndex, ArticleOut, ArticleSummary, ChapterOut
from app.services.articles import Article, Catalog, get_catalog, missing_message

router = APIRouter(prefix="/articles", tags=["articles"])


def article_out(catalog: Catalog, a: Article) -> ArticleOut:
    chapter = next((c for c in catalog.chapters if c.numeral == a.chapter), None)
    return ArticleOut(
        number=a.number,
        title=a.title,
        text=a.text,
        source=a.source,
        pages=a.pages,
        chapter=a.chapter,
        chapter_title=chapter.title if chapter else None,
        audience=a.audience,  # type: ignore[arg-type]
    )


def _ready_catalog() -> Catalog:
    # Empty when the keyword index is missing (e.g. BM25 rebuild failed at
    # startup): say so instead of claiming every article is absent.
    catalog = get_catalog()
    if not catalog.articles:
        raise HTTPException(status_code=503, detail="Mục lục chưa sẵn sàng. Vui lòng thử lại sau.")
    return catalog


@router.get("", response_model=ArticleIndex)
def list_articles() -> ArticleIndex:
    """Table of contents: chapters and article titles, no article text."""
    catalog = _ready_catalog()
    return ArticleIndex(
        source=catalog.source,
        total=len(catalog.articles),
        chapters=[
            ChapterOut(
                numeral=c.numeral,
                title=c.title,
                articles=[
                    ArticleSummary(number=a.number, title=a.title, audience=a.audience)  # type: ignore[arg-type]
                    for a in c.articles
                ],
            )
            for c in catalog.chapters
        ],
        missing=catalog.missing,
    )


@router.get("/{number}", response_model=ArticleOut)
def get_article(number: int) -> ArticleOut:
    catalog = _ready_catalog()
    article = catalog.articles.get(number)
    if article is None:
        raise HTTPException(status_code=404, detail=missing_message(number, catalog))
    return article_out(catalog, article)
