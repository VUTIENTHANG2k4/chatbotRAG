from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List

from langchain_core.embeddings import Embeddings

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


def get_embedding_model(provider: str | None = None) -> Embeddings:
    """Return a LangChain Embeddings instance.

    provider: "huggingface" (local) | "hf-inference" (same model, remote)
              | "onnx" (same model, int8 ONNX, no torch) | "openai"
    """
    provider = (provider or settings.embed_provider).lower()

    if provider in ("huggingface", "hf"):
        return _get_hf_embeddings()
    if provider == "onnx":
        return _get_onnx_embeddings()
    if provider in ("hf-inference", "huggingface-api"):
        return _get_hf_inference_embeddings()
    if provider == "openai":
        return _get_openai_embeddings()
    raise ValueError(f"Unknown embedding provider '{provider}'")


@lru_cache(maxsize=1)
def _get_hf_embeddings() -> Embeddings:
    from langchain_huggingface import HuggingFaceEmbeddings

    logger.info("Loading HuggingFace embedding model: %s", settings.hf_embed_model)
    return HuggingFaceEmbeddings(
        model_name=settings.hf_embed_model,
        model_kwargs={"device": settings.hf_device},
        encode_kwargs={"normalize_embeddings": True},
    )


class HuggingFaceInferenceEmbeddings(Embeddings):
    """Call keepitreal/vietnamese-sbert on Hugging Face Inference.

    Vectors stay 768-d and L2-normalized, matching the local index in Qdrant.
    """

    def __init__(self, model: str, token: str) -> None:
        self._model = model
        self._token = token

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        if not self._token:
            raise ValueError(
                "HF_TOKEN chưa được đặt. Tạo token đọc tại huggingface.co/settings/tokens."
            )
        from huggingface_hub import InferenceClient

        raw = InferenceClient(api_key=self._token).feature_extraction(
            texts,
            model=self._model,
            normalize=True,
        )
        return _coerce_sentence_vectors(raw, len(texts))

    def embed_query(self, text: str) -> List[float]:
        return self.embed_documents([text])[0]


def _coerce_sentence_vectors(raw: object, count: int) -> List[List[float]]:
    """Accept a sentence matrix or token tensor and return L2-normalized rows."""
    import numpy as np

    arr = np.asarray(raw, dtype=np.float32)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    elif arr.ndim == 3:
        arr = arr.mean(axis=1)
    elif arr.ndim == 2 and count == 1 and arr.shape[0] != 1:
        arr = arr.mean(axis=0, keepdims=True)
    if arr.ndim != 2 or arr.shape[0] != count:
        raise ValueError(f"Unexpected embedding shape {getattr(arr, 'shape', None)} for {count} texts")
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    norms = np.maximum(norms, 1e-12)
    return (arr / norms).astype(np.float32).tolist()


@lru_cache(maxsize=1)
def _get_hf_inference_embeddings() -> Embeddings:
    logger.info("Using Hugging Face Inference embeddings: %s", settings.hf_embed_model)
    return HuggingFaceInferenceEmbeddings(
        model=settings.hf_embed_model,
        token=settings.hf_token,
    )


class OnnxSbertEmbeddings(Embeddings):
    """vietnamese-sbert as ONNX: PhoBERT BPE + mean pooling + L2 norm.

    Vectors match sentence-transformers (cosine ~0.997 for the int8 file), so the
    existing Qdrant index stays valid. Fits Render free (512 MB) without torch.
    """

    def __init__(self, model_dir: Path, model_file: str, threads: int = 1) -> None:
        import onnxruntime as ort

        from app.utils.phobert_bpe import PhobertBPE

        opts = ort.SessionOptions()
        opts.intra_op_num_threads = max(1, threads)
        opts.inter_op_num_threads = 1
        opts.enable_cpu_mem_arena = False
        self._session = ort.InferenceSession(
            str(model_dir / model_file), opts, providers=["CPUExecutionProvider"]
        )
        self._tokenizer = PhobertBPE(model_dir)
        _release_freed_memory()

    def _embed(self, texts: List[str], batch_size: int = 16) -> List[List[float]]:
        import numpy as np

        out: List[List[float]] = []
        for start in range(0, len(texts), batch_size):
            encoded = [self._tokenizer.encode(t) for t in texts[start : start + batch_size]]
            width = max(map(len, encoded))
            ids = np.full((len(encoded), width), self._tokenizer.PAD, dtype=np.int64)
            mask = np.zeros((len(encoded), width), dtype=np.int64)
            for row, seq in enumerate(encoded):
                ids[row, : len(seq)] = seq
                mask[row, : len(seq)] = 1
            hidden = self._session.run(None, {"input_ids": ids, "attention_mask": mask})[0]
            weights = mask[..., None].astype(np.float32)
            pooled = (hidden * weights).sum(axis=1) / np.maximum(weights.sum(axis=1), 1e-9)
            out.extend(_coerce_sentence_vectors(pooled, len(encoded)))
        return out

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return self._embed(texts) if texts else []

    def embed_query(self, text: str) -> List[float]:
        return self._embed([text])[0]


def _release_freed_memory() -> None:
    """Return memory freed while loading the model to the OS (glibc only).

    Loading the ONNX file leaves ~100 MB of freed heap that glibc keeps; on a
    512 MB host that headroom matters.
    """
    import sys

    if not sys.platform.startswith("linux"):
        return
    try:
        import ctypes

        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except OSError:
        pass


def _ensure_onnx_model() -> Path:
    model_dir = Path(settings.onnx_model_dir)
    if (model_dir / settings.onnx_model_file).exists():
        return model_dir
    if not settings.onnx_model_repo:
        raise FileNotFoundError(
            f"Không thấy {model_dir / settings.onnx_model_file}. Chạy "
            "scripts/export_onnx_embedding.py hoặc đặt ONNX_MODEL_REPO."
        )
    from huggingface_hub import snapshot_download

    logger.info("Downloading ONNX embedding model from %s", settings.onnx_model_repo)
    snapshot_download(
        repo_id=settings.onnx_model_repo,
        local_dir=str(model_dir),
        allow_patterns=[settings.onnx_model_file, "vocab.txt", "bpe.codes", "added_tokens.json"],
        token=settings.hf_token or None,
    )
    return model_dir


@lru_cache(maxsize=1)
def _get_onnx_embeddings() -> Embeddings:
    model_dir = _ensure_onnx_model()
    logger.info("Loading ONNX embedding model: %s", model_dir / settings.onnx_model_file)
    return OnnxSbertEmbeddings(model_dir, settings.onnx_model_file, settings.onnx_threads)


@lru_cache(maxsize=1)
def _get_openai_embeddings() -> Embeddings:
    import os
    from langchain_openai import OpenAIEmbeddings

    api_key = os.getenv("OPENAI_API_KEY", "")
    if not api_key:
        raise ValueError("OPENAI_API_KEY not set")
    return OpenAIEmbeddings(model="text-embedding-3-small", openai_api_key=api_key)


def segment_words(text: str) -> str:
    """Join Vietnamese compound words with "_" (pyvi), as PhoBERT expects."""
    from pyvi import ViTokenizer

    return ViTokenizer.tokenize(text)


def _prepare(text: str) -> str:
    return segment_words(text) if settings.embed_word_segment else text


def embed_texts(texts: List[str], provider: str | None = None) -> List[List[float]]:
    return get_embedding_model(provider).embed_documents([_prepare(t) for t in texts])


def embed_query(query: str, provider: str | None = None) -> List[float]:
    return get_embedding_model(provider).embed_query(_prepare(query))


def get_embedding_dim(provider: str | None = None) -> int:
    """Return the dimensionality of the configured embedding model."""
    sample = embed_query("test", provider)
    return len(sample)
