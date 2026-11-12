"""Rewrite a question the way the indexed law is written, before searching.

* Abbreviations and chat shorthand are spelled out (NLĐ, HĐLĐ, BHXH, ko, đc).
* A question typed with no diacritics at all ("nguoi lao dong nghi viec bao
  truoc may ngay") gets them back. Each word is replaced by the accented form,
  among those in the indexed text with the same letters, that best fits its
  neighbours (bigram counts, Viterbi). Words the text does not know stay as
  typed. Without this the embedding of an unaccented question never clears
  the out-of-scope gate (0/80 golden questions found; eval_robustness.py).

A question with any diacritic is left alone apart from the abbreviations:
its unmarked words are meant that way ("lao", "cho", "theo").
"""
from __future__ import annotations

import math
import re
import threading
import unicodedata
from collections import Counter, defaultdict
from typing import Dict, List, Tuple

from app.services.bm25_store import corpus_key, get_corpus
from app.utils.ocr_fix import _fold, _marks, _match_case

_WORD = re.compile(r"[^\W\d_]+")

# Whole words, case-insensitive. Chat shorthand only where unambiguous.
_ABBREVIATIONS = {
    "nsdlđ": "người sử dụng lao động", "nsdld": "người sử dụng lao động",
    "nlđ": "người lao động", "nld": "người lao động",
    "hđlđ": "hợp đồng lao động", "hdld": "hợp đồng lao động",
    "bllđ": "Bộ luật Lao động", "blld": "Bộ luật Lao động",
    "bhxh": "bảo hiểm xã hội", "bhyt": "bảo hiểm y tế", "bhtn": "bảo hiểm thất nghiệp",
    # Not "k": points of a khoản are lettered a, b, ... k ("điểm k khoản 1").
    "ko": "không", "kh": "không", "đc": "được", "dc": "được",
    "j": "gì", "bn": "bao nhiêu", "ntn": "như thế nào", "ng": "người", "vs": "với",
}
_ABBR_RE = re.compile(r"(?<!\w)(" + "|".join(sorted(map(re.escape, _ABBREVIATIONS), key=len, reverse=True)) + r")(?!\w)",
                      re.IGNORECASE)

# Words of questions that legal text rarely uses: without them "bao nhieu"
# becomes "bảo nhiều" (from "bảo hiểm"). Counted as if seen _SEED_WEIGHT times.
_SEED_PHRASES = [
    "bao nhiêu", "bao lâu", "là gì", "nói gì", "quy định gì", "những gì", "như thế nào", "thế nào",
    "ra sao", "khi nào", "ở đâu", "mấy ngày", "mấy giờ", "mấy tháng", "mấy năm", "mấy lần",
    "có được không", "có phải không", "có cần không", "phần trăm", "giờ làm", "âm lịch",
    "giấy tờ gì", "tôi có", "em có", "mình có", "công ty tôi", "công ty có", "sếp", "đi làm",
    "nghỉ việc", "nghỉ làm", "làm sao", "phải làm gì", "được bao nhiêu", "tối đa bao lâu",
    "nợ lương", "lương tôi", "tôi bị", "làm thêm giờ",
]
_SEED_WEIGHT = 20
_BIGRAM_WEIGHT = 0.8
_lock = threading.Lock()
_model: Dict[str, object] = {"key": None}


def expand_abbreviations(question: str) -> str:
    return _ABBR_RE.sub(lambda m: _ABBREVIATIONS[m.group(1).lower()], question)


def _language_model() -> Tuple[Counter, Counter, Dict[str, List[str]]]:
    chunks = get_corpus()
    key = corpus_key(chunks)
    with _lock:
        if _model["key"] != key:
            unigrams: Counter = Counter()
            bigrams: Counter = Counter()
            for c in chunks:
                words = [w.lower() for w in _WORD.findall(unicodedata.normalize("NFC", c.page_content))]
                unigrams.update(words)
                bigrams.update(zip(words, words[1:]))
            for phrase in _SEED_PHRASES:
                words = phrase.split()
                for w in words:
                    unigrams[w] += _SEED_WEIGHT
                for pair in zip(words, words[1:]):
                    bigrams[pair] += _SEED_WEIGHT
            variants: Dict[str, List[str]] = defaultdict(list)
            for w in unigrams:
                variants[_fold(w)].append(w)
            _model.update(key=key, uni=unigrams, bi=bigrams, var=dict(variants))
        return _model["uni"], _model["bi"], _model["var"]  # type: ignore[return-value]


def restore_diacritics(question: str) -> str:
    """Accents for a question typed without any; other questions unchanged."""
    question = unicodedata.normalize("NFC", question)
    matches = list(_WORD.finditer(question))
    # Shorthand ("nlđ", "đc") is expanded afterwards; its "đ" is not a sign
    # that the user typed diacritics.
    words = [m for m in matches if m.group().lower() not in _ABBREVIATIONS]
    if len(words) < 2 or any(_marks(m.group()) for m in words):
        return question
    uni, bi, var = _language_model()
    if not uni:
        return question
    total = sum(uni.values())
    vocab = len(uni)

    def p_uni(w: str) -> float:
        return (uni[w] + 1) / (total + vocab)

    def p(prev: str | None, w: str) -> float:
        if prev is None or not uni[prev]:
            return p_uni(w)
        return _BIGRAM_WEIGHT * bi[(prev, w)] / uni[prev] + (1 - _BIGRAM_WEIGHT) * p_uni(w)

    typed = [m.group().lower() for m in matches]
    candidates = [[w] if w in _ABBREVIATIONS else sorted(set(var.get(_fold(w), [])) | {w}) for w in typed]
    # Viterbi over the candidate forms of each word.
    best = {c: (math.log(p(None, c)), [c]) for c in candidates[0]}
    for cands in candidates[1:]:
        best = {
            c: max(((score + math.log(p(prev, c)), path + [c]) for prev, (score, path) in best.items()),
                   key=lambda x: x[0])
            for c in cands
        }
    path = max(best.values(), key=lambda x: x[0])[1]

    out, pos = [], 0
    for m, word in zip(matches, path):
        out.append(question[pos:m.start()])
        out.append(_match_case(m.group(), word))
        pos = m.end()
    out.append(question[pos:])
    return "".join(out)


def normalize_query(question: str) -> str:
    # Diacritics first: expanding "nld" to "người lao động" would add marks and
    # stop the restoration of the rest of an unaccented question.
    return expand_abbreviations(restore_diacritics(question))
