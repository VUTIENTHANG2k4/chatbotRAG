from __future__ import annotations

import pickle

import pytest

from app.services import articles
from app.services.articles import _join, audience_of, build_catalog, get_catalog
from conftest import REAL_CORPUS, chunk


def test_join_drops_repeated_overlap():
    assert _join("báo trước ít nhất 45 ngày", "ít nhất 45 ngày; b) 30 ngày") == "báo trước ít nhất 45 ngày; b) 30 ngày"


def test_join_without_overlap_adds_newline():
    assert _join("1. Khoản một.", "2. Khoản hai.") == "1. Khoản một.\n2. Khoản hai."


def test_catalog_joins_pieces_in_order(small_corpus):
    cat = build_catalog(small_corpus)
    art = cat.articles[2]
    assert art.text == "1. Bảo đảm điều kiện làm việc và nghỉ ngơi đủ 12 giờ.\n3. Trả lương đúng hạn."
    assert art.title == "Nghĩa vụ của người sử dụng lao động"
    assert art.pages == [2]


def test_catalog_moves_chapter_heading_out_of_article(small_corpus):
    cat = build_catalog(small_corpus)
    assert [c.numeral for c in cat.chapters] == ["I", "II"]
    assert [a.number for a in cat.chapters[0].articles] == [1, 2]
    assert [a.number for a in cat.chapters[1].articles] == [4]
    assert "Chương II" not in cat.articles[2].text
    # Known title wins over the OCR line.
    assert cat.chapters[1].title == "Việc làm, tuyển dụng và quản lý lao động"


def test_wrapped_cross_reference_is_not_a_chapter(small_corpus):
    cat = build_catalog(small_corpus)
    assert "Chương XI của Bộ luật này" in cat.articles[1].text


def test_catalog_reports_missing_numbers_and_skips_notes(small_corpus):
    cat = build_catalog(small_corpus)
    assert sorted(cat.articles) == [1, 2, 4]
    assert cat.missing == [3]


@pytest.mark.parametrize("title,expected", [
    ("Quyền đơn phương chấm dứt hợp đồng lao động của người lao động", "worker"),
    ("Quyền đơn phương chấm dứt hợp đồng lao động của người sử dụng lao động", "employer"),
    ("Quyền và nghĩa vụ của người lao động", "worker"),
    ("Bảo đảm việc làm cho lao động nghỉ thai sản", "general"),
    ("Hợp đồng lao động", "general"),
    ("Nghĩa vụ của người sử dụng lao động đối với người lao động", "general"),
])
def test_audience_of(title, expected):
    assert audience_of(title) == expected


@pytest.mark.skipif(not REAL_CORPUS.exists(), reason="needs build/hf-space index")
def test_real_index_catalog():
    cat = build_catalog(pickle.load(open(REAL_CORPUS, "rb")))
    assert len(cat.articles) == 216
    assert cat.missing == [76, 77, 78, 79]
    # Chapter boundaries of Bộ luật Lao động 2019.
    starts = {c.numeral: c.articles[0].number for c in cat.chapters}
    assert starts == {
        "I": 1, "II": 9, "III": 13, "IV": 59, "V": 63, "VI": 90, "VII": 105, "VIII": 117,
        "IX": 132, "X": 135, "XI": 143, "XII": 168, "XIII": 170, "XIV": 179, "XV": 212,
        "XVI": 214, "XVII": 218,
    }
    art35 = cat.articles[35]
    for fact in ("45 ngày", "30 ngày", "03 ngày làm việc"):
        assert art35.text.count(fact) == 1, fact
    assert all(a.text for a in cat.articles.values())
    assert not any("Chương" in a.text[-80:] and a.text[-80:].isupper() for a in cat.articles.values())


def test_wrapped_title_is_rejoined():
    from conftest import chunk

    head = "Điều 36. Quyền đơn phương chấm dứt hợp đồng lao động của người sử"
    cat = build_catalog([chunk("36", head, "dụng lao động\n1. Người sử dụng lao động có quyền.", 1)])
    art = cat.articles[36]
    assert art.title == "Quyền đơn phương chấm dứt hợp đồng lao động của người sử dụng lao động"
    assert art.text == "1. Người sử dụng lao động có quyền."
    assert art.audience == "employer"


def test_page_number_lines_are_dropped_but_khoan_numbers_stay():
    from conftest import chunk

    head = "Điều 104. Thưởng"
    body = "1. Thưởng là số tiền.\n42\n2. Quy chế thưởng theo Luật số\n113/2025/QH15."
    art = build_catalog([chunk("104", head, body, 1)]).articles[104]
    assert art.text == "1. Thưởng là số tiền.\n2. Quy chế thưởng theo Luật số\n113/2025/QH15."


def test_catalog_keeps_to_the_main_document(small_corpus):
    other = chunk("1", "Điều 1. Phạm vi điều chỉnh của nghị định", "Nghị định này quy định.", 0)
    other.metadata["source"] = "nghi-dinh.pdf"
    cat = build_catalog([other] + small_corpus)
    assert cat.source == "18-vbhn-vpqh.pdf"
    assert cat.articles[1].title == "Quyền của người lao động"
    assert cat.articles[1].meta["source"] == "18-vbhn-vpqh.pdf"


def test_catalog_cache_sees_a_change_in_the_middle(monkeypatch, small_corpus):
    corpus = list(small_corpus)
    monkeypatch.setattr(articles, "get_corpus", lambda: corpus)
    assert "Trả lương đúng hạn" in get_catalog().articles[2].text
    fixed = corpus[2].model_copy(update={"page_content": corpus[2].page_content.replace("đúng hạn", "đủ, đúng hạn")})
    corpus = corpus[:2] + [fixed] + corpus[3:]  # a reindex replaces the list
    assert "Trả lương đủ, đúng hạn" in get_catalog().articles[2].text


def test_lettered_article_is_not_merged(small_corpus):
    extra = chunk("2a", "Điều 2a. Điều bổ sung", "Nội dung chèn thêm.", 9)
    cat = build_catalog(small_corpus + [extra])
    assert "Nội dung chèn thêm" not in cat.articles[2].text
