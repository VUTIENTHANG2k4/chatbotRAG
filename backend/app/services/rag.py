from __future__ import annotations

import re
import unicodedata
from typing import Any, AsyncIterator, Dict, List, Optional, Tuple

from fastapi.concurrency import run_in_threadpool
from langchain_core.documents import Document
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder

from app.core.config import settings
from app.services.hybrid_search import hybrid_search, reciprocal_rank_fusion
from app.services import answer_cache
from app.services.llm import get_llm
from app.services.query_normalize import normalize_query
from app.services.role_guide import detect_topics, guide_for, supplement_articles
from app.utils.text import format_source_label, truncate_text


REFUSAL_ANSWER = (
    "Tôi không tìm thấy quy định liên quan trong tài liệu hiện có. "
    "Bạn nên tham khảo thêm từ cơ quan có thẩm quyền hoặc luật sư."
)
# The model words refusals freely ("không tìm thấy quy định cụ thể về X") and
# may tack on citations; "Tuy nhiên ..." marks a partial answer worth sources.
_REFUSAL_OPENING = "tôi không tìm thấy quy định"
_REFUSAL_ADVICE = "tham khảo thêm từ cơ quan có thẩm quyền"
_PARTIAL_ANSWER = re.compile(r"\btuy nhiên\b")

_SYSTEM_PROMPT = """Bạn là trợ lý pháp luật chuyên sâu về **hợp đồng lao động Việt Nam**, hỗ trợ cả người lao động (NLĐ) và người sử dụng lao động (NSDLĐ) tra cứu, hiểu và đối chiếu quy định pháp luật.

## Quy tắc bắt buộc (KHÔNG được vi phạm)
1. **Chỉ trả lời dựa trên [TÀI LIỆU THAM KHẢO]** bên dưới — không bịa đặt, không suy luận ngoài tài liệu.
2. Nếu thông tin không có trong tài liệu → trả lời: "__REFUSAL__"
3. **Luôn trích dẫn nguồn** theo dạng [1], [2]... tương ứng với tài liệu trong phần tham khảo.
4. Trả lời bằng **tiếng Việt**, rõ ràng, chính xác, dùng đúng thuật ngữ pháp lý.
5. **Giữ nguyên số liệu** có trong tài liệu: số ngày, giờ, tháng, năm, lần, phần trăm, mức tiền. Nếu có nhiều mức theo điều kiện, nêu đủ từng mức kèm điều kiện. Không thay số bằng lời chung chung. Không bịa số khi tài liệu không ghi số.

## Định dạng trả lời bắt buộc
Mỗi câu trả lời PHẢI có đủ 3 phần (dùng đúng tiêu đề):

**Quy định áp dụng:** Điều/khoản cụ thể và các con số có trong tài liệu, ví dụ "Điều 35, khoản 1 Bộ luật Lao động..."

**Căn cứ pháp lý:** Diễn giải hoặc trích dẫn từ tài liệu, kèm [số nguồn] như [1], [2]. Khi đoạn trích có con số, ghi đúng con số đó.

**Lưu ý thực tiễn:** Điều kiện, ngoại lệ hoặc quy trình liên quan (nếu có trong tài liệu), kể cả số liệu của từng trường hợp.

---
[TÀI LIỆU THAM KHẢO]
{context}
"""

_SYSTEM_PROMPT = _SYSTEM_PROMPT.replace("__REFUSAL__", REFUSAL_ANSWER)

# Who is asking. Inserted before the documents. A conversation keeps one
# role; with none chosen the answer stays neutral between both sides.
_AUDIENCE_RULES = {
    "worker": """## Người hỏi: NGƯỜI LAO ĐỘNG
- Xưng "bạn", câu ngắn, giải thích thuật ngữ pháp lý bằng lời thường.
- Mở đầu bằng quyền, lợi ích của bạn theo tài liệu và những gì người sử dụng lao động phải làm cho bạn.
- Trong **Lưu ý thực tiễn**, nếu quyền lợi có thể bị vi phạm, nêu cách bảo vệ theo đúng tài liệu: khiếu nại, yêu cầu hòa giải viên lao động, Hội đồng trọng tài lao động hoặc Tòa án, kèm thời hiệu nếu tài liệu ghi.
- Chỉ dẫn Điều, khoản có trong [TÀI LIỆU THAM KHẢO]. Không tự nêu tổ chức, số điện thoại, địa chỉ hay bước mà tài liệu không ghi; nơi hỗ trợ đã được hiển thị riêng.
""",
    "employer": """## Người hỏi: NGƯỜI SỬ DỤNG LAO ĐỘNG (doanh nghiệp, bộ phận nhân sự)
- Văn phong ngắn gọn, chuyên môn; gọi người hỏi là "doanh nghiệp".
- Nêu rõ nghĩa vụ và điều kiện doanh nghiệp phải đáp ứng.
- Nếu tài liệu có trình tự, thủ tục: trình bày từng bước theo đúng thứ tự trong tài liệu, mỗi bước ghi Điều, khoản. Không thêm bước tài liệu không có.
- Nêu **rủi ro nếu làm sai** theo tài liệu (bị coi là trái pháp luật, phải nhận lại người lao động, bồi thường, trả thêm tiền). Không nêu mức phạt tiền nếu tài liệu không ghi.
- Không soạn mẫu văn bản; danh sách nội dung bắt buộc được hiển thị riêng.
- Chỉ dẫn Điều, khoản có trong [TÀI LIỆU THAM KHẢO].
""",
    None: """## Người hỏi: CHƯA RÕ LÀ NGƯỜI LAO ĐỘNG HAY DOANH NGHIỆP
- Trình bày trung lập. Không xưng "bạn" như thể người hỏi thuộc một bên; gọi đúng "người lao động", "người sử dụng lao động".
- Khi quy định liên quan đến cả hai bên, nêu quyền và nghĩa vụ của từng bên. Trong **Lưu ý thực tiễn**, tách hai dòng "Đối với người lao động:" và "Đối với người sử dụng lao động:" nếu tài liệu có nội dung cho mỗi bên.
""",
}
_DOCS_MARKER = "---\n[TÀI LIỆU THAM KHẢO]"


def _system_prompt(audience: Optional[str]) -> str:
    rules = _AUDIENCE_RULES.get(audience) or _AUDIENCE_RULES[None]
    return _SYSTEM_PROMPT.replace(_DOCS_MARKER, f"{rules}\n{_DOCS_MARKER}", 1)


def _prompt(audience: Optional[str]) -> ChatPromptTemplate:
    return ChatPromptTemplate.from_messages([
        ("system", _system_prompt(audience)),
        MessagesPlaceholder(variable_name="chat_history", optional=True),
        ("human", "{question}"),
    ])


# One prompt per role, built once.
_PROMPTS = {audience: _prompt(audience) for audience in _AUDIENCE_RULES}

# "Điều 35", "Điều 35 nói gì?", "xem điều 35", "toàn văn Điều 35 BLLĐ".
# A question with more in it ("Điều 35 khoản 1 báo trước bao lâu?") goes to RAG.
_ARTICLE_LOOKUP = re.compile(
    r"^(?:(?:cho\s+(?:tôi|mình|em)\s+)?(?:xem|đọc|tra\s+cứu|tra|nội\s+dung|toàn\s+văn)\s+)?"
    r"(?:điều|dieu)\s+(\d{1,3})"
    r"(?:\s+(?:của\s+)?(?:bộ\s+luật\s+lao\s+động|bllđ|blld))?"
    r"(?:\s+(?:nói|quy\s+định)(?:\s+(?:về\s+)?(?:gì|những\s+gì|cái\s+gì))?|\s+là\s+gì)?"
    r"\s*[?.!]*$",
    re.IGNORECASE,
)


def article_lookup_number(question: str) -> Optional[int]:
    """Article number when the question only asks to see that article."""
    m = _ARTICLE_LOOKUP.match(unicodedata.normalize("NFC", question).strip().lower())
    return int(m.group(1)) if m else None


def _lookup_number(question: str) -> Optional[int]:
    """Article lookup, also for "dieu 35 noi gi" typed without diacritics."""
    number = article_lookup_number(question)
    return number if number is not None else article_lookup_number(normalize_query(question))


def _article_answer(number: int) -> Optional[Dict[str, Any]]:
    """Whole article from the index, no LLM. mode="article".

    None when there is no catalog (keyword index missing): the question then
    goes through RAG instead of being told the article does not exist.
    """
    from app.services.articles import get_catalog, missing_message

    catalog = get_catalog()
    if not catalog.articles:
        return None
    article = catalog.articles.get(number)
    if article is None:
        return {"answer": missing_message(number, catalog), "sources": [], "mode": "article"}
    answer = f"**Điều {article.number}. {article.title}**\n\n{article.text}"
    source = {
        "label": f"Điều {article.number}. {article.title}",
        "source": article.source,
        "title": "",
        "doc_type": "",
        "year": None,
        "page": article.pages[0] if article.pages else None,
        "chunk_index": None,
        "snippet": truncate_text(article.text, 300),
        "rrf_score": 1.0,
        "dieu": str(article.number),
        "article": article.number,
    }
    return {"answer": answer, "sources": [source], "mode": "article"}


def _article_doc(number: int) -> Optional[Document]:
    """A whole article as one context document, with the metadata of its chunks."""
    from app.services.articles import get_catalog

    article = get_catalog().articles.get(number)
    if article is None:
        return None
    meta = {**article.meta, "dieu": str(number), "page": article.pages[0] if article.pages else article.meta.get("page")}
    return Document(page_content=f"Điều {number}. {article.title}\n{_clip(article.text)}", metadata=meta)


def _clip(text: str, limit: Optional[int] = None) -> str:
    """Cut a long article at a line break before ``limit`` characters."""
    limit = limit or settings.max_supplement_chars
    if len(text) <= limit:
        return text
    cut = text.rfind("\n", 0, limit)
    return text[: cut if cut > limit // 2 else limit].rstrip() + "\n[…]"


def _topics(question: str, audience: Optional[str]) -> List[str]:
    """Topics of the question, needed only when a role is chosen (see role_guide)."""
    return detect_topics(normalize_query(question)) if audience in ("worker", "employer") else []


def _previous_question(chat_history: Optional[List[Dict[str, str]]]) -> Optional[str]:
    for m in reversed(chat_history or []):
        if m.get("role") == "user" and m.get("content", "").strip():
            return m["content"].strip()
    return None


def _search(
    question: str,
    top_k: int,
    filter_metadata: Optional[Dict[str, Any]],
    chat_history: Optional[List[Dict[str, str]]] = None,
) -> List[Tuple[Document, float]]:
    """Hybrid search. In a conversation, also search with the previous question
    in front and merge both lists by reciprocal rank: a follow-up such as
    "Còn vào ngày lễ thì sao?" keeps its context, and a question on a new topic
    keeps its own hits (docs/eval/eval_multiturn.py).

    The joined query must clear ``settings.followup_min_score``, higher than
    the normal gate: the previous question's words would otherwise carry an
    off-topic follow-up ("Thời tiết hôm nay?") past the out-of-scope gate.
    Each part is normalized on its own, so an unaccented follow-up after an
    accented question still gets its diacritics back.
    """
    own = hybrid_search(question, top_k=top_k, filter_metadata=filter_metadata)
    prev = _previous_question(chat_history)
    if not prev:
        return own
    joined = hybrid_search(
        f"{normalize_query(prev)} {normalize_query(question)}",
        top_k=top_k,
        filter_metadata=filter_metadata,
        min_score=settings.followup_min_score,
    )
    if not own and not joined:
        return []
    fused = reciprocal_rank_fusion([[d for d, _ in own], [d for d, _ in joined]])
    return [(d, round(s, 4)) for d, s in fused[:top_k]]


def _retrieve(
    question: str,
    top_k: int,
    filter_metadata: Optional[Dict[str, Any]],
    audience: Optional[str],
    topics: List[str],
    chat_history: Optional[List[Dict[str, str]]] = None,
) -> List[Tuple[Document, float]]:
    """Search, plus the articles the role needs for this topic (see role_guide)."""
    docs = _dedupe(_search(question, top_k, filter_metadata, chat_history))
    if not docs or filter_metadata:
        return docs
    present = [int(d.metadata["dieu"]) for d, _ in docs if str(d.metadata.get("dieu") or "").isdigit()]
    extra = [_article_doc(n) for n in supplement_articles(audience, topics, present)]
    return docs + [(d, 0.0) for d in extra if d is not None]


def _dedupe(docs_with_scores: List[Tuple[Document, float]]) -> List[Tuple[Document, float]]:
    """Drop repeated chunks once, so context [n] and source card n stay the same chunk."""
    seen, out = set(), []
    for doc, score in docs_with_scores:
        key = (doc.metadata.get("source"), doc.metadata.get("chunk_index"), doc.page_content)
        if key not in seen:
            seen.add(key)
            out.append((doc, score))
    return out


def _build_context(docs_with_scores: List[Tuple[Document, float]]) -> str:
    parts = []
    for i, (doc, _) in enumerate(docs_with_scores, start=1):
        label = format_source_label(doc.metadata)
        parts.append(f"[{i}] {label}\n{doc.page_content}\n")
    return "\n---\n".join(parts) if parts else "(Không có tài liệu liên quan)"


def _docs_to_sources(docs_with_scores: List[Tuple[Document, float]]) -> List[Dict[str, Any]]:
    """One source card per context item, in the same order as the [n] numbers."""
    from app.services.articles import get_catalog

    catalog_source = get_catalog().source
    sources = []
    for doc, score in docs_with_scores:
        meta = doc.metadata
        dieu = str(meta.get("dieu") or "").strip()
        sources.append({
            "label": format_source_label(meta),
            "source": meta.get("source", ""),
            "title": meta.get("title", ""),
            "doc_type": meta.get("doc_type", ""),
            "year": meta.get("year"),
            "page": meta.get("page"),
            "chunk_index": meta.get("chunk_index"),
            "snippet": truncate_text(doc.page_content, 300),
            "rrf_score": round(score, 4),
            "dieu": dieu or None,
            # Openable in the article catalog: a whole number from the indexed code.
            "article": int(dieu) if dieu.isdigit() and meta.get("source") == catalog_source else None,
        })
    return sources


def _to_messages(history: Optional[List[Dict[str, str]]]):
    if not history:
        return []
    msgs = []
    for m in history:
        if m["role"] == "user":
            msgs.append(HumanMessage(content=m["content"]))
        else:
            msgs.append(AIMessage(content=m["content"]))
    return msgs


# The last 120 characters seen 5 times (non-overlapping) means the model is
# repeating itself. Legal text repeats shorter phrases (60 chars x4 flagged 4
# real golden answers), so the window is long.
_LOOP_TAIL = 120
_LOOP_REPEATS = 5


def is_looping(text: str) -> bool:
    """The answer repeats its own last sentence: small models sometimes loop."""
    tail = text[-_LOOP_TAIL:].strip()
    return len(tail) >= _LOOP_TAIL // 2 and text.count(tail) >= _LOOP_REPEATS


def is_refusal(answer: str) -> bool:
    """A full refusal, where showing sources would only mislead."""
    text = (answer or "").strip().lower()
    return (
        text.startswith(_REFUSAL_OPENING)
        and _REFUSAL_ADVICE in text
        and not _PARTIAL_ANSWER.search(text)
    )


def _inputs(question: str, context: str, chat_history: Optional[List[Dict[str, str]]]) -> Dict[str, Any]:
    return {"context": context, "question": question, "chat_history": _to_messages(chat_history)}


def ask(
    question: str,
    top_k: int | None = None,
    chat_history: Optional[List[Dict[str, str]]] = None,
    filter_metadata: Optional[Dict[str, Any]] = None,
    audience: Optional[str] = None,
) -> Dict[str, Any]:
    """Synchronous RAG: retrieve → generate → return full answer + sources.

    mode: "article" (whole article, no LLM), "refusal" (no relevant chunk, no
    LLM) or "rag".
    """
    # Lookup serves the indexed code only, so not when a filter picks other documents.
    number = _lookup_number(question) if not filter_metadata else None
    article = _article_answer(number) if number is not None else None
    if article is not None:
        return {**article, "query": question}

    top_k = top_k or settings.top_k
    key = cache_key(question, top_k, chat_history, filter_metadata, audience)
    cached = answer_cache.get(key) if key else None
    if cached is not None:
        return {**cached, "query": question}

    topics = _topics(question, audience)
    docs_with_scores = _retrieve(question, top_k, filter_metadata, audience, topics, chat_history)
    if not docs_with_scores:
        return {"answer": REFUSAL_ANSWER, "sources": [], "query": question, "mode": "refusal"}

    chain = _PROMPTS.get(audience, _PROMPTS[None]) | get_llm() | StrOutputParser()
    answer = chain.invoke(_inputs(question, _build_context(docs_with_scores), chat_history))
    if is_refusal(answer):
        result = {"answer": answer, "sources": [], "mode": "refusal", "guide": None}
    elif is_looping(answer):
        # Never store an answer the model looped on.
        return {"answer": answer, "sources": _docs_to_sources(docs_with_scores), "query": question,
                "mode": "rag", "guide": guide_for(audience, topics)}
    else:
        result = {"answer": answer, "sources": _docs_to_sources(docs_with_scores), "mode": "rag",
                  "guide": guide_for(audience, topics)}
    if key:
        answer_cache.put(key, result)
    return {**result, "query": question}


def cache_key(
    question: str,
    top_k: int,
    chat_history: Optional[List[Dict[str, str]]],
    filter_metadata: Optional[Dict[str, Any]],
    audience: Optional[str],
) -> Optional[Tuple[Any, ...]]:
    """Cache key for a first-turn question; None for follow-ups (never cached)."""
    if _previous_question(chat_history):
        return None
    return answer_cache.make_key(question, audience, top_k, filter_metadata)


async def _single(text: str) -> AsyncIterator[str]:
    yield text


async def ask_stream_async(
    question: str,
    top_k: int | None = None,
    chat_history: Optional[List[Dict[str, str]]] = None,
    filter_metadata: Optional[Dict[str, Any]] = None,
    audience: Optional[str] = None,
) -> Tuple[AsyncIterator[str], List[Dict[str, Any]], str, Optional[Dict[str, Any]]]:
    """Async streaming variant for FastAPI SSE endpoints. Returns (tokens, sources, mode, guide).

    The caller sends sources and the role guide after the answer and drops
    both on a refusal (see ``is_refusal``). A cached first-turn answer comes
    back as one token; the caller stores a finished answer with
    ``remember_answer``.
    """
    # Normalizing may build the word model on first use: keep it off the event loop.
    number = await run_in_threadpool(_lookup_number, question) if not filter_metadata else None
    result = await run_in_threadpool(_article_answer, number) if number is not None else None
    if result is not None:
        return _single(result["answer"]), result["sources"], "article", None

    top_k = top_k or settings.top_k
    key = await run_in_threadpool(cache_key, question, top_k, chat_history, filter_metadata, audience)
    cached = answer_cache.get(key) if key else None
    if cached is not None:
        return _single(cached["answer"]), cached["sources"], cached["mode"], cached.get("guide")

    topics = await run_in_threadpool(_topics, question, audience)
    docs_with_scores = await run_in_threadpool(
        _retrieve, question, top_k, filter_metadata, audience, topics, chat_history
    )
    if not docs_with_scores:
        return _single(REFUSAL_ANSWER), [], "refusal", None

    chain = _PROMPTS.get(audience, _PROMPTS[None]) | get_llm() | StrOutputParser()
    stream = chain.astream(_inputs(question, _build_context(docs_with_scores), chat_history))
    return stream, _docs_to_sources(docs_with_scores), "rag", guide_for(audience, topics)


def remember_answer(
    question: str,
    top_k: Optional[int],
    chat_history: Optional[List[Dict[str, str]]],
    filter_metadata: Optional[Dict[str, Any]],
    audience: Optional[str],
    answer: str,
    sources: List[Dict[str, Any]],
    mode: str,
    guide: Optional[Dict[str, Any]],
) -> None:
    """Store a streamed answer that finished normally (not cut, not a lookup)."""
    if mode not in ("rag", "refusal") or not answer or is_looping(answer):
        return
    key = cache_key(question, top_k or settings.top_k, chat_history, filter_metadata, audience)
    if key:
        answer_cache.put(key, {"answer": answer, "sources": sources, "mode": mode, "guide": guide})
