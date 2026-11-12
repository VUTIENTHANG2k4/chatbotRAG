"""Article lookup and audience prompts, without a real LLM or index."""
from __future__ import annotations

import pytest
from langchain_core.documents import Document
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from app.services import rag


@pytest.mark.parametrize("question,number", [
    ("Điều 35", 35),
    ("điều 35 nói gì?", 35),
    ("Điều 35 quy định gì", 35),
    ("Điều 35 quy định về gì?", 35),
    ("xem Điều 139", 139),
    ("Cho tôi xem điều 3", 3),
    ("toàn văn Điều 25 Bộ luật Lao động", 25),
    ("tra cứu điều 46 BLLĐ", 46),
    ("dieu 35", 35),
    ("Điều 3 là gì?", 3),
])
def test_article_lookup_matches(question, number):
    assert rag.article_lookup_number(question) == number


@pytest.mark.parametrize("question", [
    "Điều 35 khoản 1 báo trước bao nhiêu ngày?",
    "Người lao động là gì?",
    "Theo Điều 35, tôi nghỉ việc phải báo trước bao lâu?",
    "điều kiện làm thêm giờ",
    "Điều chỉnh lương có cần ký phụ lục không?",
])
def test_article_lookup_ignores_questions(question):
    assert rag.article_lookup_number(question) is None


def test_no_audience_is_neutral():
    prompt = rag._system_prompt(None)
    assert "Người hỏi: CHƯA RÕ" in prompt and "Đối với người sử dụng lao động:" in prompt
    assert rag._system_prompt("unknown") == prompt


@pytest.mark.parametrize("audience,marker", [
    ("worker", "NGƯỜI LAO ĐỘNG"),
    ("employer", "NGƯỜI SỬ DỤNG LAO ĐỘNG"),
    (None, "CHƯA RÕ"),
])
def test_audience_rules_sit_before_documents(audience, marker):
    prompt = rag._system_prompt(audience)
    assert prompt.index(f"Người hỏi: {marker}") < prompt.index(rag._DOCS_MARKER)
    assert prompt.count("{context}") == 1
    # Grounding rules stay in place.
    assert "Chỉ trả lời dựa trên [TÀI LIỆU THAM KHẢO]" in prompt


def _boom(*_, **__):
    raise AssertionError("must not be called")


def test_article_question_skips_retrieval_and_llm(monkeypatch, small_corpus):
    monkeypatch.setattr("app.services.articles.get_corpus", lambda: small_corpus)
    monkeypatch.setattr(rag, "hybrid_search", _boom)
    monkeypatch.setattr(rag, "get_llm", _boom)
    out = rag.ask("Điều 2 nói gì?")
    assert out["mode"] == "article"
    assert out["answer"].startswith("**Điều 2. Nghĩa vụ của người sử dụng lao động**")
    assert out["sources"][0]["dieu"] == "2"


def test_missing_article_says_so(monkeypatch, small_corpus):
    monkeypatch.setattr("app.services.articles.get_corpus", lambda: small_corpus)
    monkeypatch.setattr(rag, "get_llm", _boom)
    out = rag.ask("Điều 3")
    assert out["mode"] == "article" and out["sources"] == []
    assert "không có trong bản văn bản đang dùng" in out["answer"]


def test_audience_reaches_the_llm(monkeypatch):
    seen = {}

    def fake_llm(prompt_value):
        seen["system"] = prompt_value.to_messages()[0].content
        return AIMessage(content="**Quy định áp dụng:** Điều 1 [1].")

    doc = Document(page_content="Điều 1. Quyền\n1. Nội dung.", metadata={"source": "x.pdf", "dieu": "1"})
    monkeypatch.setattr(rag, "hybrid_search", lambda *a, **k: [(doc, 0.5)])
    monkeypatch.setattr(rag, "get_llm", lambda: RunnableLambda(fake_llm))

    out = rag.ask("Tôi có quyền gì?", audience="worker")
    assert out["mode"] == "rag" and out["sources"][0]["dieu"] == "1"
    assert "Người hỏi: NGƯỜI LAO ĐỘNG" in seen["system"]

    rag.ask("Tôi có quyền gì?")
    assert "Người hỏi: CHƯA RÕ" in seen["system"]


def _llm_seeing(seen):
    def fake_llm(prompt_value):
        seen["system"] = prompt_value.to_messages()[0].content
        return AIMessage(content="**Quy định áp dụng:** Điều 35 [1].")
    return lambda: RunnableLambda(fake_llm)


def _fake_article(n):
    return Document(page_content=f"Điều {n}. Tiêu đề {n}\nNội dung {n}.", metadata={"source": "x.pdf", "dieu": str(n)})


def test_worker_dispute_adds_dispute_articles_and_guide(monkeypatch):
    seen = {}
    doc = Document(page_content="Điều 35. Quyền đơn phương", metadata={"source": "x.pdf", "dieu": "35"})
    monkeypatch.setattr(rag, "hybrid_search", lambda *a, **k: [(doc, 0.5)])
    monkeypatch.setattr(rag, "_article_doc", _fake_article)
    monkeypatch.setattr(rag, "get_llm", _llm_seeing(seen))

    out = rag.ask("Công ty nợ lương 2 tháng, tôi làm gì?", audience="worker")
    assert [s["dieu"] for s in out["sources"]] == ["35", "187", "190"]
    assert "[3] " in seen["system"] and "Nội dung 190." in seen["system"]
    assert out["guide"]["key"] == "worker_help"
    assert all("check" not in item for item in out["guide"]["items"])

    out = rag.ask("Công ty nợ lương 2 tháng, tôi làm gì?")
    assert [s["dieu"] for s in out["sources"]] == ["35"] and out["guide"] is None


def test_employer_guide_follows_topic(monkeypatch):
    doc = Document(page_content="Điều 119. Đăng ký nội quy", metadata={"source": "x.pdf", "dieu": "119"})
    monkeypatch.setattr(rag, "hybrid_search", lambda *a, **k: [(doc, 0.5)])
    monkeypatch.setattr(rag, "_article_doc", _fake_article)
    monkeypatch.setattr(rag, "get_llm", _llm_seeing({}))

    out = rag.ask("Có phải đăng ký nội quy không?", audience="employer")
    assert [s["dieu"] for s in out["sources"]] == ["119", "118"]
    assert out["guide"]["key"] == "employer_rules"
    assert rag.ask("Lương thử việc tối thiểu?", audience="employer")["guide"] is None


def test_follow_up_also_searches_with_previous_question(monkeypatch):
    seen = []
    a = Document(page_content="Điều 98. Làm thêm giờ ngày lễ", metadata={"source": "x.pdf", "dieu": "98", "chunk_index": 1})
    b = Document(page_content="Điều 112. Nghỉ lễ", metadata={"source": "x.pdf", "dieu": "112", "chunk_index": 2})

    def fake_search(query, top_k, filter_metadata=None, min_score=None):
        seen.append((query, min_score))
        return [(a, 0.1)] if query.startswith("Làm thêm") else [(b, 0.1)]

    monkeypatch.setattr(rag, "hybrid_search", fake_search)
    history = [{"role": "user", "content": "Làm thêm giờ được trả bao nhiêu?"}, {"role": "assistant", "content": "…"}]
    docs = rag._search("Còn ngày lễ?", 8, None, history)
    # The joined query must clear the stricter follow-up gate.
    assert seen == [("Còn ngày lễ?", None),
                    ("Làm thêm giờ được trả bao nhiêu? Còn ngày lễ?", rag.settings.followup_min_score)]
    assert {d.metadata["dieu"] for d, _ in docs} == {"98", "112"}
    seen.clear()
    rag._search("Còn ngày lễ?", 8, None, [])
    assert seen == [("Còn ngày lễ?", None)]


def test_off_topic_follow_up_is_refused(monkeypatch):
    # Neither the question alone nor the joined query clears its gate.
    monkeypatch.setattr(rag, "hybrid_search", lambda *a, **k: [])
    monkeypatch.setattr(rag, "get_llm", _boom)
    history = [{"role": "user", "content": "Thời gian thử việc tối đa?"}, {"role": "assistant", "content": "…"}]
    out = rag.ask("Thời tiết Hà Nội hôm nay thế nào?", chat_history=history)
    assert out["mode"] == "refusal"


def test_sources_match_context_numbers(monkeypatch):
    heading = "Điều 36. Quyền đơn phương chấm dứt hợp đồng lao động của người sử dụng lao động\n"
    a = Document(page_content=heading + "1. Khoản một.", metadata={"source": "x.pdf", "dieu": "36", "page": 9, "chunk_index": 1})
    b = Document(page_content=heading + "2. Khoản hai.", metadata={"source": "x.pdf", "dieu": "36", "page": 9, "chunk_index": 2})
    docs = rag._dedupe([(a, 0.3), (b, 0.2), (a, 0.1)])
    monkeypatch.setattr("app.services.articles.get_corpus", lambda: [])
    sources = rag._docs_to_sources(docs)
    # Same heading on one page is still two chunks: two cards, in context order.
    assert [s["chunk_index"] for s in sources] == [1, 2]
    assert rag._build_context(docs).count("[2] ") == 1


def test_article_link_only_for_the_indexed_code(monkeypatch, small_corpus):
    monkeypatch.setattr("app.services.articles.get_corpus", lambda: small_corpus)
    own = Document(page_content="Điều 1.", metadata={"source": "18-vbhn-vpqh.pdf", "dieu": "1"})
    other = Document(page_content="Điều 5.", metadata={"source": "nghi-dinh.pdf", "dieu": "5"})
    lettered = Document(page_content="Điều 2a.", metadata={"source": "18-vbhn-vpqh.pdf", "dieu": "2a"})
    sources = rag._docs_to_sources([(own, 0.3), (other, 0.2), (lettered, 0.1)])
    assert [s["article"] for s in sources] == [1, None, None]


def test_lookup_skipped_when_filtering(monkeypatch, small_corpus):
    monkeypatch.setattr("app.services.articles.get_corpus", lambda: small_corpus)
    doc = Document(page_content="Điều 2. Nghĩa vụ", metadata={"source": "nghi-dinh.pdf", "dieu": "2"})
    monkeypatch.setattr(rag, "hybrid_search", lambda *a, **k: [(doc, 0.5)])
    monkeypatch.setattr(rag, "get_llm", _llm_seeing({}))
    out = rag.ask("Điều 2 nói gì?", filter_metadata={"doc_type": "Nghị định"})
    assert out["mode"] == "rag"


def test_added_articles_are_clipped():
    text = "\n".join(f"{i}. " + "x" * 300 for i in range(1, 20))
    clipped = rag._clip(text, 1000)
    assert len(clipped) <= 1010 and clipped.endswith("[…]")
    assert rag._clip("ngắn", 1000) == "ngắn"


def test_filters_skip_supplements(monkeypatch):
    doc = Document(page_content="Điều 35.", metadata={"source": "x.pdf", "dieu": "35"})
    monkeypatch.setattr(rag, "hybrid_search", lambda *a, **k: [(doc, 0.5)])
    monkeypatch.setattr(rag, "_article_doc", _fake_article)
    docs = rag._retrieve("nợ lương", 8, {"year": "2019"}, "worker", ["dispute"])
    assert len(docs) == 1


def test_article_question_without_catalog_goes_to_rag(monkeypatch):
    monkeypatch.setattr("app.services.articles.get_corpus", lambda: [])
    doc = Document(page_content="Điều 35. Quyền", metadata={"source": "x.pdf", "dieu": "35"})
    monkeypatch.setattr(rag, "hybrid_search", lambda *a, **k: [(doc, 0.5)])
    monkeypatch.setattr(rag, "get_llm", _llm_seeing({}))
    out = rag.ask("Điều 35 nói gì?")
    assert out["mode"] == "rag" and out["sources"][0]["dieu"] == "35"


def test_no_hits_refuses_without_llm(monkeypatch):
    monkeypatch.setattr(rag, "hybrid_search", lambda *a, **k: [])
    monkeypatch.setattr(rag, "get_llm", _boom)
    out = rag.ask("Visa Schengen cần giấy tờ gì?")
    assert out["mode"] == "refusal" and out["answer"] == rag.REFUSAL_ANSWER


def test_loop_detection():
    sentence = "Người lao động có quyền nghỉ việc theo Điều 35 khi không được trả đủ lương. "
    assert rag.is_looping("Mở đầu. " + sentence * 10)
    assert not rag.is_looping("Mở đầu. " + sentence * 2 + "Kết luận khác hẳn với câu trước đó nhé.")
    assert not rag.is_looping("ngắn")
