from __future__ import annotations

import numpy as np
import pytest

from app.core.config import settings
from app.services.embeddings import OnnxSbertEmbeddings

MODEL_DIR = settings.onnx_model_dir
HAS_MODEL = (MODEL_DIR / settings.onnx_model_file).exists()
try:
    import onnxruntime  # noqa: F401
    HAS_ORT = True
except ImportError:
    HAS_ORT = False
needs_model = pytest.mark.skipif(
    not (HAS_MODEL and HAS_ORT), reason="needs onnxruntime + scripts/export_onnx_embedding.py"
)

SAMPLES = [
    "Thời gian thử việc tối đa là bao lâu?",
    "Điều 25. Thời gian thử việc\nThời gian thử việc do hai bên thỏa thuận, chỉ được thử việc một lần.",
    "nghi viec phai bao truoc may ngay",
    "NLĐ bị phạt 500.000đ vì đi muộn 15' — có đúng luật (Điều 127) không???",
    "a",
]


class _FakeTokenizer:
    PAD = 1

    def encode(self, text: str) -> list[int]:
        return [0] + [10 + (ord(c) % 7) for c in text] + [2]


class _FakeSession:
    """last_hidden_state = one-hot of token id, so pooling is easy to check by hand."""

    def run(self, _outputs, feeds):
        ids = feeds["input_ids"]
        hidden = np.zeros(ids.shape + (20,), dtype=np.float32)
        np.put_along_axis(hidden, ids[..., None], 1.0, axis=-1)
        return [hidden]


def _fake_embedder() -> OnnxSbertEmbeddings:
    emb = object.__new__(OnnxSbertEmbeddings)
    emb._session = _FakeSession()
    emb._tokenizer = _FakeTokenizer()
    return emb


def test_padding_does_not_change_vectors():
    emb = _fake_embedder()
    texts = ["ab", "abcdefghij", "x"]
    batched = np.array(emb.embed_documents(texts))
    single = np.array([emb.embed_query(t) for t in texts])
    np.testing.assert_allclose(batched, single, atol=1e-6)
    np.testing.assert_allclose(np.linalg.norm(batched, axis=1), 1.0, atol=1e-6)
    # The pad id (1) never contributes, even though the short rows are padded with it.
    assert np.all(batched[:, 1] == 0)


def test_empty_input():
    assert _fake_embedder().embed_documents([]) == []


def test_missing_model_without_repo_fails_clearly(monkeypatch, tmp_path):
    from app.services import embeddings

    monkeypatch.setattr(settings, "onnx_model_dir", tmp_path)
    monkeypatch.setattr(settings, "onnx_model_repo", "")
    with pytest.raises(FileNotFoundError, match="export_onnx_embedding"):
        embeddings._ensure_onnx_model()


def test_missing_model_is_downloaded_from_repo(monkeypatch, tmp_path):
    import huggingface_hub

    from app.services import embeddings

    calls = []
    monkeypatch.setattr(settings, "onnx_model_dir", tmp_path)
    monkeypatch.setattr(settings, "onnx_model_repo", "someone/vietnamese-sbert-onnx")
    monkeypatch.setattr(huggingface_hub, "snapshot_download", lambda **kw: calls.append(kw))
    assert embeddings._ensure_onnx_model() == tmp_path
    assert calls[0]["repo_id"] == "someone/vietnamese-sbert-onnx"
    assert settings.onnx_model_file in calls[0]["allow_patterns"]
    assert "bpe.codes" in calls[0]["allow_patterns"]


@needs_model
def test_tokenizer_matches_transformers():
    transformers = pytest.importorskip("transformers")
    from app.utils.phobert_bpe import PhobertBPE

    ref = transformers.AutoTokenizer.from_pretrained(settings.hf_embed_model)
    ours = PhobertBPE(MODEL_DIR)
    long_text = " ".join(SAMPLES * 40)
    for text in SAMPLES + [long_text]:
        assert ours.encode(text) == ref(text, truncation=True, max_length=256)["input_ids"]


@needs_model
def test_onnx_matches_sentence_transformers():
    st = pytest.importorskip("sentence_transformers")
    ref = st.SentenceTransformer(settings.hf_embed_model, device="cpu").encode(
        SAMPLES, normalize_embeddings=True
    )
    got = np.array(OnnxSbertEmbeddings(MODEL_DIR, settings.onnx_model_file).embed_documents(SAMPLES))
    assert got.shape == ref.shape == (len(SAMPLES), 768)
    assert (got * ref).sum(axis=1).min() > 0.98
