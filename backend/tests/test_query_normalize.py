from __future__ import annotations

import pytest

from app.services import query_normalize as qn
from conftest import chunk


@pytest.fixture
def law(monkeypatch):
    text = ("Người lao động có quyền đơn phương chấm dứt hợp đồng lao động nhưng phải báo trước "
            "cho người sử dụng lao động. Người lao động được nghỉ hằng năm. Bảo hiểm xã hội.")
    monkeypatch.setattr(qn, "get_corpus", lambda: [chunk("35", "Điều 35. Quyền", text, 1)])
    qn._model["key"] = None


def test_abbreviations_are_spelled_out():
    assert qn.expand_abbreviations("NLĐ nghỉ việc, NSDLĐ có phải trả BHXH ko?") == (
        "người lao động nghỉ việc, người sử dụng lao động có phải trả bảo hiểm xã hội không?")
    # Only whole words.
    assert qn.expand_abbreviations("Ngày nghỉ không lương") == "Ngày nghỉ không lương"


def test_diacritics_restored_from_the_law_and_question_words(law):
    assert qn.restore_diacritics("Nguoi lao dong phai bao truoc bao nhieu ngay?") == (
        "Người lao động phải báo trước bao nhiêu ngày?")


def test_question_with_any_diacritic_is_left_alone(law):
    q = "Người lao dong nghỉ hằng năm"
    assert qn.restore_diacritics(q) == q


def test_unknown_words_stay_as_typed(law):
    assert qn.restore_diacritics("Visa Schengen") == "Visa Schengen"


def test_shorthand_in_unaccented_question_keeps_restoration(law):
    assert qn.normalize_query("nld phai bao truoc bao nhieu ngay") == (
        "người lao động phải báo trước bao nhiêu ngày")


def test_point_k_of_a_clause_is_not_expanded():
    assert qn.expand_abbreviations("Điểm k khoản 1 Điều 125") == "Điểm k khoản 1 Điều 125"
