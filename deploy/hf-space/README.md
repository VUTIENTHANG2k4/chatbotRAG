---
title: Legal RAG API
emoji: ⚖️
colorFrom: blue
colorTo: yellow
sdk: docker
app_port: 7860
pinned: false
short_description: API hỏi đáp Bộ luật Lao động Việt Nam có trích Điều
---

# Legal RAG API

Backend FastAPI của chatbot hỏi đáp Bộ luật Lao động (VBHN 18/VBHN-VPQH).
Giao diện: https://legal-rag-three.vercel.app

- Embedding: `AITeamVN/Vietnamese_Embedding`, chạy trong container
- Tìm kiếm: Qdrant (file) + BM25 bigram, RRF, top 8
- LLM: Gemini (secret `GOOGLE_API_KEY`)

Endpoint: `GET /api/v1/health`, `POST /api/v1/chat`.
