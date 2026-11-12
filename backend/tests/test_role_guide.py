from __future__ import annotations

import pickle
import re
import unicodedata

import pytest

from app.services.articles import build_catalog
from app.services.role_guide import GUIDES, detect_topics, guide_for, supplement_articles, topics_of
from conftest import REAL_CORPUS


def _fold(text: str) -> str:
    """Lowercase, no accents, single spaces: OCR drops and swaps diacritics."""
    text = unicodedata.normalize("NFD", text.lower()).replace("đ", "d")
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", text)


def test_topics():
    assert topics_of("Công ty nợ lương 2 tháng, tôi có được nghỉ ngay không?") == ["dispute"]
    assert set(topics_of("Thủ tục xử lý kỷ luật sa thải gồm những bước nào?")) >= {"discipline", "termination"}
    assert topics_of("Công ty 15 người có phải đăng ký nội quy không?") == ["rules"]
    assert topics_of("Sinh con thứ hai được nghỉ bao lâu?") == []
    # "phép" ends in "ép" but is not coercion.
    assert topics_of("Nghỉ phép năm được bao nhiêu ngày?") == []
    assert topics_of("Công ty có cho phép làm thêm giờ không?") == []
    assert topics_of("Công ty ép tôi ký đơn nghỉ việc") == ["dispute", "termination"]
    # Procedure questions are not disputes.
    assert topics_of("Thủ tục xử lý kỷ luật lao động gồm những bước nào?") == ["discipline"]
    assert topics_of("Nghỉ việc riêng khi kết hôn được mấy ngày?") == []


def test_supplements_by_role_and_topic():
    assert supplement_articles("worker", ["dispute"], present=[35]) == [187, 190]
    assert supplement_articles("worker", ["dispute"], present=[190]) == [187]
    assert supplement_articles("employer", ["dispute"], present=[]) == []
    assert supplement_articles(None, ["dispute"], present=[]) == []
    assert supplement_articles("employer", ["discipline", "termination"], present=[]) == [122, 123, 37]


def test_guide_choice():
    assert guide_for("worker", ["dispute"])["key"] == "worker_help"
    assert guide_for("worker", ["termination"])["key"] == "worker_help"
    # Not under a question about annual leave or overtime rates.
    assert guide_for("worker", []) is None
    assert guide_for("worker", ["rules"]) is None
    assert guide_for("employer", ["rules"])["key"] == "employer_rules"
    assert guide_for("employer", ["discipline", "termination"])["key"] == "employer_discipline"
    assert guide_for("employer", []) is None
    assert guide_for(None, ["rules"]) is None
    assert "check" not in guide_for("worker", ["dispute"])["items"][0]


def test_detect_topics_adds_nearest_examples(monkeypatch):
    monkeypatch.setattr("app.services.role_guide._knn_topics", lambda q: ["termination"])
    assert detect_topics("Công ty giải thể thì tôi được gì?") == ["termination"]
    assert detect_topics("Công ty nợ lương, giải thể") == ["dispute", "termination"]


def test_detect_topics_falls_back_to_keywords(monkeypatch):
    def broken(q):
        raise RuntimeError("no model")
    monkeypatch.setattr("app.services.role_guide._knn_topics", broken)
    assert detect_topics("Công ty nợ lương 2 tháng") == ["dispute"]


@pytest.mark.skipif(not REAL_CORPUS.exists(), reason="needs build/hf-space index")
def test_guide_facts_are_in_the_articles():
    catalog = build_catalog(pickle.load(open(REAL_CORPUS, "rb")))
    missing = []
    for guide in GUIDES.values():
        for item in guide.items:
            assert item.dieu in catalog.articles, (guide.key, item.dieu)
            body = _fold(catalog.articles[item.dieu].text)
            missing += [(guide.key, item.dieu, p) for p in item.check if _fold(p) not in body]
            assert item.check, (guide.key, item.text)
    assert not missing
