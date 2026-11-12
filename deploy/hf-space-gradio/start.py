"""Hugging Face Space entry point (Gradio SDK, free CPU basic).

Docker Spaces need a paid plan, so the Space uses the Gradio SDK only as a
Python runtime: this script runs the FastAPI backend on port 7860 directly.
Settings mirror deploy/hf-space/Dockerfile. GOOGLE_API_KEY is a Space secret.
"""
import os

SETTINGS = {
    "LLM_PROVIDER": "gemini",
    "GEMINI_MODEL": "gemini-3.8-flash",
    "EMBED_PROVIDER": "huggingface",
    "HF_EMBED_MODEL": "AITeamVN/Vietnamese_Embedding",
    "EMBED_WORD_SEGMENT": "false",
    "BM25_BIGRAMS": "true",
    "TOP_K": "8",
    "QDRANT_URL": "",
    "AUTO_INGEST": "false",
    "ENABLE_ADMIN_API": "false",
    "TRUST_PROXY_HEADERS": "true",
    "CORS_ORIGIN_REGEX": r"https://.*\.vercel\.app",
}
for key, value in SETTINGS.items():
    os.environ.setdefault(key, value)

if __name__ == "__main__":
    import uvicorn

    # One worker: BM25 and Qdrant local storage live in this process.
    uvicorn.run("app.main:app", host="0.0.0.0", port=int(os.environ.get("PORT", "7860")), workers=1)
