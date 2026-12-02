from __future__ import annotations

from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    """Centralized application settings (loaded from .env)."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── App ──────────────────────────────────────────────────────────────
    app_name: str = "Legal RAG API"
    app_version: str = "1.0.0"
    api_prefix: str = "/api/v1"
    cors_origins: List[str] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )
    # Optional regex so a Vercel frontend can call this API from the browser.
    # Example: https://.*\.vercel\.app
    cors_origin_regex: str = ""

    # ── LLM (default: Ollama local) ──────────────────────────────────────
    llm_provider: str = "ollama"
    ollama_model: str = "qwen2.5:7b"
    ollama_base_url: str = "http://localhost:11434"
    # Measured prompt: ~1.5k tokens for 8 chunks, ~2.8k with a role's added
    # articles and history, plus the answer. 2048 drops the start of the
    # prompt (the rules); 8192 was ~14x slower on the dev machine.
    ollama_num_ctx: int = 4096
    # Unloads after this long idle; reloading costs ~20 s plus a slow first
    # prompt (~30 s) on the dev machine.
    ollama_keep_alive: str = "30m"
    ollama_repeat_penalty: float = 1.1
    # Output cap. Normal answers are under ~800 tokens (3.3k chars); without a
    # cap qwen2.5:3b sometimes loops: one golden answer ran 3 h, 147k chars.
    llm_max_tokens: int = 900
    # Upper bound for one answer (stream stops, sync call raises).
    llm_timeout_s: float = 90.0
    # Load models and caches at startup (services/warmup.py).
    warmup_on_start: bool = True
    # Finished first-turn answers kept in memory (services/answer_cache.py); 0 = off.
    answer_cache_size: int = 256
    # gemini-2.5-flash returns 404 for new API keys; Google points those keys at 3.8.
    gemini_model: str = "gemini-3.8-flash"
    # Loaded from GOOGLE_API_KEY so a local .env works the same as Cloud Run env.
    google_api_key: str = ""

    # ── Embeddings (default: HuggingFace local) ──────────────────────────
    # huggingface = local sentence-transformers. hf-inference = same model via API.
    # onnx = same model as int8 ONNX on CPU, no torch (scripts/export_onnx_embedding.py).
    embed_provider: str = "huggingface"
    hf_embed_model: str = "keepitreal/vietnamese-sbert"
    hf_device: str = "cpu"
    hf_token: str = ""
    # PhoBERT-based models (vietnamese-sbert) are trained on word-segmented text
    # ("hợp_đồng lao_động"). Changing this needs a reindex: vectors must match.
    embed_word_segment: bool = False
    # EMBED_PROVIDER=onnx: model dir with model file + vocab.txt + bpe.codes.
    # If the file is missing and onnx_model_repo is set, it is downloaded from the Hub.
    onnx_model_dir: Path = BASE_DIR / "storage" / "models" / "vietnamese-sbert-onnx"
    onnx_model_file: str = "model_q8.onnx"
    onnx_model_repo: str = ""
    onnx_threads: int = 1

    # ── Storage paths ─────────────────────────────────────────────────────
    data_dir: Path = BASE_DIR / "data"
    qdrant_path: Path = BASE_DIR / "storage" / "vector_db"
    bm25_index_path: Path = BASE_DIR / "storage" / "bm25_index"
    qdrant_collection: str = "legal_documents"
    # Empty = file-based Qdrant at qdrant_path. Set to use Qdrant Cloud/server;
    # BM25 is then rebuilt in memory from Qdrant payloads instead of pickle files.
    qdrant_url: str = ""
    qdrant_api_key: str = ""

    # ── Deployment ────────────────────────────────────────────────────────
    auto_ingest: bool = True
    enable_admin_api: bool = True

    # ── Rate limit (per client IP, chat endpoints) ─────────────────────────
    rate_limit_per_minute: int = 10  # 0 = off
    # Behind Render/Vercel proxies the socket IP is the proxy; read X-Forwarded-For.
    trust_proxy_headers: bool = False

    # ── Chunking ──────────────────────────────────────────────────────────
    # Primary split is by Điều (see app.utils.legal_chunk). These bound a piece
    # after the heading is repeated on every sub-chunk of a long article.
    chunk_size: int = 512
    chunk_overlap: int = 50

    # ── Retrieval ─────────────────────────────────────────────────────────
    top_k: int = 5
    rrf_k: int = 60
    # Max chunks of one Điều in the final top-k (0 = no cap). A cap of 1 found
    # more articles but lost the chunk with the answer's number; see .env.example.
    max_chunks_per_article: int = 0
    # Add syllable bigrams to BM25 tokens. Local pickle needs a rebuild after change.
    bm25_bigrams: bool = False
    # Cosine floor for the vector branch (0 = off). Golden set 2026-10-14:
    # in-scope top-1 >= 0.531, out-of-scope 0.296-0.625. No chunk above it
    # means the question is out of scope and is refused without calling the LLM.
    vector_min_score: float = 0.45
    # A follow-up is also searched with the previous question in front. That
    # joined query lifts off-topic questions too (cosine 0.42-0.55 on
    # multiturn_set ood_follow, 0.51-0.76 on real follow-ups), so it must
    # clear this higher bar to let a question past the out-of-scope gate.
    followup_min_score: float = 0.58
    # Whole articles added for a role's topic are clipped to this length so
    # the prompt rules stay inside the model's context.
    max_supplement_chars: int = 1800

    # ── Rerank ────────────────────────────────────────────────────────────
    # none = RRF order. local = cross-encoder via sentence-transformers.
    rerank_provider: str = "none"
    rerank_model: str = "BAAI/bge-reranker-v2-m3"
    # Fused candidates scored by the reranker; each branch fetches this many.
    rerank_candidates: int = 30

    # ── Upload limits ─────────────────────────────────────────────────────
    max_upload_size_mb: int = 50

    @property
    def use_remote_qdrant(self) -> bool:
        return bool(self.qdrant_url.strip())

    def ensure_dirs(self) -> None:
        dirs = [self.data_dir]
        if not self.use_remote_qdrant:
            dirs += [self.qdrant_path, self.bm25_index_path]
        for d in dirs:
            d.mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.ensure_dirs()
