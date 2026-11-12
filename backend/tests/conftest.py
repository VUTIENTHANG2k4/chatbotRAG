from __future__ import annotations

import sys
from pathlib import Path

import pytest
from langchain_core.documents import Document

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

# Index built by scripts/stage_hf_space.py; tests that need real data skip without it.
REAL_CORPUS = BACKEND.parent / "build" / "hf-space" / "storage" / "bm25_index" / "bm25_corpus.pkl"

SOURCE = "18-vbhn-vpqh.pdf"


@pytest.fixture(autouse=True)
def _empty_answer_cache():
    """Each test starts without answers stored by another test."""
    from app.services import answer_cache

    answer_cache.clear()
    yield
    answer_cache.clear()


@pytest.fixture(autouse=True)
def _keywords_only_topics(monkeypatch):
    """Unit tests never load the embedding model: topic detection uses keywords."""
    monkeypatch.setattr("app.services.role_guide._knn_topics", lambda q: [])


def chunk(dieu: str, heading: str, body: str, index: int, page: int = 1) -> Document:
    text = f"{heading}\n{body}" if heading else body
    return Document(
        page_content=text,
        metadata={"source": SOURCE, "dieu": dieu, "dieu_heading": heading,
                  "chunk_index": index, "page": page},
    )


@pytest.fixture
def small_corpus() -> list[Document]:
    """Three articles over two chapters, with the quirks of the real index:
    a long article split with overlap (and stored out of order), a chapter
    heading at the tail of an article, a wrapped cross-reference that looks
    like a heading, a gap in numbering, and a note chunk with no article.
    """
    h1 = "Điều 1. Quyền của người lao động"
    h2 = "Điều 2. Nghĩa vụ của người sử dụng lao động"
    h4 = "Điều 4. Tiền lương"
    return [
        chunk("", "", "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM", 0),
        chunk("1", h1, "1. Được làm việc theo quy định tại Mục 1\nChương XI của Bộ luật này.", 1),
        chunk("2", h2, "nghỉ ngơi đủ 12 giờ.\n3. Trả lương đúng hạn.\nChương II\nTIỀN LƯƠNG", 3, page=2),
        chunk("2", h2, "1. Bảo đảm điều kiện làm việc và nghỉ ngơi đủ 12 giờ.", 2, page=2),
        chunk("4", h4, "Tiền lương do hai bên thỏa thuận.", 4, page=3),
    ]
