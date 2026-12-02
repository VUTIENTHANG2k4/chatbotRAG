"""PhoBERT BPE tokenizer in pure Python (encode only).

Port of ``transformers.PhobertTokenizer`` so the ONNX embedder runs without
transformers or torch. Token ids match the original exactly; see
``tests/test_onnx_embeddings.py``.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Tuple

_WORD = re.compile(r"\S+\n?")


class PhobertBPE:
    BOS, PAD, EOS, UNK = 0, 1, 2, 3

    def __init__(self, model_dir: Path, max_len: int = 256) -> None:
        self.max_len = max_len
        self.encoder: Dict[str, int] = {"<s>": 0, "<pad>": 1, "</s>": 2, "<unk>": 3}
        for line in (model_dir / "vocab.txt").read_text(encoding="utf-8").splitlines():
            if not line:
                continue
            tok = line.rsplit(" ", 1)[0]
            if tok not in self.encoder:
                self.encoder[tok] = len(self.encoder)
        added = model_dir / "added_tokens.json"
        if added.exists():
            self.encoder.update(json.loads(added.read_text(encoding="utf-8")))
        lines = (model_dir / "bpe.codes").read_text(encoding="utf-8").split("\n")[:-1]
        merges = [tuple(m.split()[:-1]) for m in lines]
        self.ranks: Dict[Tuple[str, ...], int] = {m: i for i, m in enumerate(merges)}
        self._bpe = lru_cache(maxsize=50_000)(self._bpe_uncached)

    def _bpe_uncached(self, token: str) -> str:
        word: Tuple[str, ...] = tuple(token[:-1]) + (token[-1] + "</w>",)
        pairs = set(zip(word, word[1:]))
        if not pairs:
            return token
        while True:
            bigram = min(pairs, key=lambda p: self.ranks.get(p, float("inf")))
            if bigram not in self.ranks:
                break
            first, second = bigram
            merged: List[str] = []
            i = 0
            while i < len(word):
                try:
                    j = word.index(first, i)
                except ValueError:
                    merged.extend(word[i:])
                    break
                merged.extend(word[i:j])
                i = j
                if i < len(word) - 1 and word[i + 1] == second:
                    merged.append(first + second)
                    i += 2
                else:
                    merged.append(word[i])
                    i += 1
            word = tuple(merged)
            if len(word) == 1:
                break
            pairs = set(zip(word, word[1:]))
        return "@@ ".join(word)[:-4]

    def encode(self, text: str) -> List[int]:
        """``<s> ids </s>``, truncated to ``max_len`` like sentence-transformers."""
        ids: List[int] = []
        for w in _WORD.findall(text):
            ids.extend(self.encoder.get(t, self.UNK) for t in self._bpe(w).split(" "))
        return [self.BOS] + ids[: self.max_len - 2] + [self.EOS]
