"""Whole articles (Điều) rebuilt from indexed chunks, and the table of contents.

Chunks hold one article each, with the heading repeated and a small overlap
between consecutive pieces of a long article. Here the pieces are joined back
in order, chapter headings ("Chương II ...") found at the tail of an article
are moved into the table of contents, and each article gets a rough audience
tag from its title.
"""
from __future__ import annotations

import hashlib
import re
import threading
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from langchain_core.documents import Document

from app.services.bm25_store import get_corpus

# Official chapter titles for documents whose scanned headings OCR badly.
# Keyed by source file, then roman numeral.
_KNOWN_CHAPTER_TITLES: Dict[str, Dict[str, str]] = {
    "18-vbhn-vpqh.pdf": {
        "I": "Những quy định chung",
        "II": "Việc làm, tuyển dụng và quản lý lao động",
        "III": "Hợp đồng lao động",
        "IV": "Giáo dục nghề nghiệp và phát triển kỹ năng nghề",
        "V": "Đối thoại tại nơi làm việc, thương lượng tập thể, thỏa ước lao động tập thể",
        "VI": "Tiền lương",
        "VII": "Thời giờ làm việc, thời giờ nghỉ ngơi",
        "VIII": "Kỷ luật lao động, trách nhiệm vật chất",
        "IX": "An toàn, vệ sinh lao động",
        "X": "Những quy định riêng đối với lao động nữ và bảo đảm bình đẳng giới",
        "XI": "Những quy định riêng đối với lao động chưa thành niên và một số lao động khác",
        "XII": "Bảo hiểm xã hội, bảo hiểm y tế, bảo hiểm thất nghiệp",
        "XIII": "Tổ chức đại diện người lao động tại cơ sở",
        "XIV": "Giải quyết tranh chấp lao động",
        "XV": "Quản lý nhà nước về lao động",
        "XVI": "Thanh tra lao động, xử lý vi phạm pháp luật về lao động",
        "XVII": "Điều khoản thi hành",
    },
}

# A chapter heading starts a line: "Chương XII" then an upper-case title on
# the same or next line. "Chương XI của Bộ luật này" (a cross-reference that
# OCR wrapped onto a new line) is not a heading.
_CHAPTER = re.compile(r"(?m)^[ \t]*Ch(?:ươ|uo|ư|u)ng[ \t]+([IVXLC]+)\b[ \t]*(.*)$")
_MAX_OVERLAP = 200

AUDIENCE_WORKER = "worker"
AUDIENCE_EMPLOYER = "employer"
AUDIENCE_GENERAL = "general"


@dataclass
class Article:
    number: int
    title: str
    text: str
    source: str
    pages: List[int]
    chapter: Optional[str] = None
    audience: str = AUDIENCE_GENERAL
    # Metadata of the article's first chunk (title, doc_type, year...), for
    # labelling the article when it is added to an answer's context.
    meta: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Chapter:
    numeral: str
    title: str
    articles: List[Article] = field(default_factory=list)


@dataclass
class Catalog:
    source: str
    chapters: List[Chapter]
    articles: Dict[int, Article]
    missing: List[int]


def _join(a: str, b: str) -> str:
    """Append b to a, dropping the prefix of b that repeats the end of a."""
    for k in range(min(len(a), len(b), _MAX_OVERLAP), 9, -1):
        if a.endswith(b[:k]):
            return a + b[k:]
    return f"{a}\n{b}"


# Printed page numbers left on their own line by OCR ("53").
_PAGE_NUMBER_LINE = re.compile(r"(?m)^[ \t]*\d{1,3}[ \t]*(?:\n|$)")


def _body(chunk: Document, heading: str) -> str:
    text = chunk.page_content
    if heading and text.startswith(heading):
        text = text[len(heading):]
    return _PAGE_NUMBER_LINE.sub("", text).strip("\n")


def _is_heading(rest: str, next_line: str) -> bool:
    title = rest.strip() or next_line.strip()
    letters = [c for c in title if c.isalpha()]
    return bool(letters) and sum(c.isupper() for c in letters) / len(letters) > 0.8


def _split_chapter(text: str) -> tuple[str, Optional[str], str]:
    """Cut a trailing chapter heading off an article body."""
    for m in _CHAPTER.finditer(text):
        after = text[m.end():].lstrip("\n")
        next_line = after.split("\n", 1)[0]
        if _is_heading(m.group(2), next_line):
            title_lines = [m.group(2).strip()] if m.group(2).strip() else []
            for line in after.split("\n"):
                if not line.strip() or not _is_heading(line, ""):
                    break
                title_lines.append(line.strip())
            return text[: m.start()].rstrip(), m.group(1), " ".join(t for t in title_lines if t)
    return text, None, ""


def _continue_title(title: str, text: str) -> tuple[str, str]:
    """Rejoin a heading OCR wrapped onto the next line.

    "Điều 36. ... của người sử" + body "dụng lao động\\n1. ..." -> full title.
    The body proper starts with a khoản number or a capital letter.
    """
    for _ in range(3):  # long titles wrap over up to three lines
        first, _, rest = text.partition("\n")
        if not (first and first[0].islower() and len(first) < 100 and not title.endswith((".", ":"))):
            break
        title, text = f"{title} {first.strip()}", rest.lstrip("\n")
    return title, text


def audience_of(title: str) -> str:
    """Rough tag from the article title; "chung" when it names both or neither."""
    t = title.lower()
    employer = "người sử dụng lao động" in t
    worker = "người lao động" in t.replace("người sử dụng lao động", "") or "lao động nữ" in t
    if employer and not worker:
        return AUDIENCE_EMPLOYER
    if worker and not employer:
        return AUDIENCE_WORKER
    return AUDIENCE_GENERAL


def _main_source(chunks: List[Document]) -> Optional[str]:
    """The document with the most article chunks: the code the catalog is for."""
    counts = Counter(
        (c.metadata or {}).get("source")
        for c in chunks
        if re.match(r"\d+", str((c.metadata or {}).get("dieu") or ""))
    )
    return counts.most_common(1)[0][0] if counts else None


def build_catalog(chunks: List[Document], source: Optional[str] = None) -> Catalog:
    """Group the chunks of one document into articles and chapters.

    With several documents indexed, ``source`` defaults to the one with the
    most article chunks, so another file's "Điều 35" never mixes in.
    """
    source = source or _main_source(chunks)
    by_article: Dict[int, List[Document]] = {}
    for c in chunks:
        meta = c.metadata or {}
        if meta.get("source") != source:
            continue
        m = re.match(r"\d+", str(meta.get("dieu") or ""))
        if not m:
            continue
        by_article.setdefault(int(m.group()), []).append(c)

    known_titles = _KNOWN_CHAPTER_TITLES.get(source or "", {})
    chapters: List[Chapter] = []
    articles: Dict[int, Article] = {}
    pending: Optional[Chapter] = Chapter("I", known_titles.get("I", ""))

    for number in sorted(by_article):
        parts = sorted(by_article[number], key=lambda d: d.metadata.get("chunk_index") or 0)
        heading = parts[0].metadata.get("dieu_heading") or f"Điều {number}."
        text = ""
        for p in parts:
            body = _body(p, heading)
            text = _join(text, body) if text else body
        text, numeral, ocr_title = _split_chapter(text)

        title = re.sub(r"^Điều\s+\d+\s*[.:]?\s*", "", heading).strip()
        title, text = _continue_title(title, text)
        article = Article(
            number=number,
            title=title,
            text=text.strip(),
            source=parts[0].metadata.get("source", ""),
            pages=sorted({p.metadata.get("page") for p in parts if p.metadata.get("page")}),
            audience=audience_of(title),
            meta=dict(parts[0].metadata),
        )
        if pending is not None:
            chapters.append(pending)
            pending = None
        chapters[-1].articles.append(article)
        article.chapter = chapters[-1].numeral
        articles[number] = article
        if numeral:
            pending = Chapter(numeral, known_titles.get(numeral) or ocr_title.title())

    highest = max(articles) if articles else 0
    missing = [n for n in range(1, highest + 1) if n not in articles]
    return Catalog(source=source or "", chapters=chapters, articles=articles, missing=missing)


_cache_lock = threading.Lock()
_cache: Dict[str, object] = {"key": None, "catalog": None}


def missing_message(number: int, catalog: Catalog) -> str:
    if number in catalog.missing:
        return f"Điều {number} không có trong bản văn bản đang dùng (bản scan thiếu trang)."
    return f"Không có Điều {number} trong văn bản đang dùng."


def get_catalog() -> Catalog:
    """Catalog of the indexed document, rebuilt when any chunk changes."""
    chunks = get_corpus()
    digest = hashlib.blake2b(digest_size=16)
    for c in chunks:
        digest.update(c.page_content.encode("utf-8"))
        digest.update(str(c.metadata.get("source")).encode("utf-8"))
    key = (len(chunks), digest.hexdigest())
    with _cache_lock:
        if _cache["key"] != key:
            _cache["catalog"] = build_catalog(chunks)
            _cache["key"] = key
        return _cache["catalog"]  # type: ignore[return-value]
