# Hugging Face Space (Docker, CPU basic: 2 vCPU, 16 GB RAM).
# The embedding model runs in this container, so no Inference API credits are
# needed. The index is built offline (backend/scripts/stage_hf_space.py) and
# shipped in storage/; the Space never ingests documents.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN useradd -m -u 1000 user
WORKDIR /home/user/app

COPY requirements.txt .
# torch CPU wheel first, so requirements.txt does not pull CUDA libraries.
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu \
    && pip install -r requirements.txt

# WORKDIR was created by root; the app creates data/ and storage/ subfolders at
# startup (settings.ensure_dirs), so the user must own it.
RUN chown -R user:user /home/user/app

USER user
ENV HF_HOME=/home/user/hf \
    HF_EMBED_MODEL=AITeamVN/Vietnamese_Embedding
# Bake the model into the image: cold starts load it from disk.
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('${HF_EMBED_MODEL}')"

COPY --chown=user app ./app
COPY --chown=user storage ./storage

# Retrieval settings chosen on the golden set (docs/agent-history step 17).
# GOOGLE_API_KEY is a Space secret, set in the Space settings.
ENV HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1 \
    LLM_PROVIDER=gemini \
    GEMINI_MODEL=gemini-3.8-flash \
    EMBED_PROVIDER=huggingface \
    EMBED_WORD_SEGMENT=false \
    BM25_BIGRAMS=true \
    TOP_K=8 \
    QDRANT_URL= \
    AUTO_INGEST=false \
    ENABLE_ADMIN_API=false \
    TRUST_PROXY_HEADERS=true \
    CORS_ORIGIN_REGEX=https://.*\.vercel\.app \
    PORT=7860

EXPOSE 7860
# One worker: BM25 and Qdrant local storage live in this process.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --workers 1"]
