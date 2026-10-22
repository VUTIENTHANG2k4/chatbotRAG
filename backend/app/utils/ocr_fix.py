"""Fix OCR diacritic errors using the document's own word statistics.

Tesseract sometimes drops or swaps Vietnamese tone marks ("Nguoi lao động",
"Hợp dong"), and repeats the same mistake ("lao dong" 32 times). A word is
replaced by a more frequent form with the same letters once diacritics are
removed and more marks, but only when the neighbouring words strongly prefer
it: "lao động" is far more common in the text than "lao dong". Real words that
share letters with a frequent word ("tránh" vs "tranh") are never changed.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter, defaultdict

_WORD = re.compile(r"[^\W\d_]+")

# A candidate must be this much more frequent than the form it replaces,
_MIN_RATIO = 3
# and its bigrams with the same neighbours this much more frequent.
_MIN_CONTEXT = 3
_CONTEXT_RATIO = 10


def _fold(word: str) -> str:
    word = word.replace("đ", "d").replace("Đ", "D")
    nfd = unicodedata.normalize("NFD", word)
    return "".join(c for c in nfd if not unicodedata.combining(c)).lower()


def _marks(word: str) -> int:
    nfd = unicodedata.normalize("NFD", word)
    return sum(unicodedata.combining(c) > 0 for c in nfd) + word.lower().count("đ")


def _match_case(src: str, dst: str) -> str:
    if src.isupper() and len(src) > 1:
        return dst.upper()
    if src[:1].isupper():
        return dst[:1].upper() + dst[1:]
    return dst


def fix_diacritics(text: str) -> tuple[str, list[tuple[str, str]]]:
    """Return corrected text and the (old, new) replacements made."""
    text = unicodedata.normalize("NFC", text)
    matches = list(_WORD.finditer(text))
    words = [m.group().lower() for m in matches]
    unigrams = Counter(words)
    bigrams = Counter(zip(words, words[1:]))

    variants: dict[str, list[str]] = defaultdict(list)
    for w in unigrams:
        variants[_fold(w)].append(w)

    def context(i: int, w: str) -> int:
        left = bigrams[(words[i - 1], w)] if i > 0 else 0
        right = bigrams[(w, words[i + 1])] if i + 1 < len(words) else 0
        return left + right

    out: list[str] = []
    changes: list[tuple[str, str]] = []
    pos = 0
    for i, m in enumerate(matches):
        w = words[i]
        replacement = None
        best, best_ctx = None, 0
        for v in variants[_fold(w)]:
            # Only restore marks OCR dropped. Swapping one tone for another
            # ("bổ" -> "bồ") follows OCR noise in the counts too often.
            if v == w or _marks(v) <= _marks(w) or unigrams[v] < _MIN_RATIO * unigrams[w]:
                continue
            ctx = context(i, v)
            if ctx > best_ctx:
                best, best_ctx = v, ctx
        if best and best_ctx >= max(_MIN_CONTEXT, _CONTEXT_RATIO * context(i, w)):
            replacement = _match_case(m.group(), best)
        out.append(text[pos:m.start()])
        if replacement:
            out.append(replacement)
            changes.append((m.group(), replacement))
        else:
            out.append(m.group())
        pos = m.end()
    out.append(text[pos:])
    return "".join(out), changes
