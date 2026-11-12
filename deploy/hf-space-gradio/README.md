---
title: Legal RAG API
emoji: ⚖️
colorFrom: blue
colorTo: yellow
sdk: gradio
sdk_version: 6.28.0
python_version: "3.11"
app_file: start.py
pinned: false
short_description: API hỏi đáp Bộ luật Lao động Việt Nam có trích Điều
---

# Legal RAG API

Backend FastAPI của chatbot hỏi đáp Bộ luật Lao động (VBHN 18/VBHN-VPQH).
Giao diện: https://legal-rag-three.vercel.app

Space dùng Gradio SDK chỉ làm môi trường Python (Docker Space cần gói trả phí):
`start.py` chạy thẳng FastAPI trên cổng 7860.

- Embedding: `AITeamVN/Vietnamese_Embedding`, chạy trong Space (tải lần khởi động đầu)
- Tìm kiếm: Qdrant (file) + BM25 bigram, RRF, top 8; index dựng sẵn trong `storage/`
- LLM: Gemini (secret `GOOGLE_API_KEY`)

Endpoint: `GET /api/v1/health`, `POST /api/v1/chat`, `POST /api/v1/chat/stream`,
`GET /api/v1/articles`, `GET /api/v1/articles/{n}`.

- Câu hỏi được chuẩn hóa trước khi tìm (viết tắt, khôi phục dấu khi gõ không dấu)
- `audience` = `worker` / `employer` / bỏ trống: giọng trả lời, Điều bổ sung theo chủ đề và khung hướng dẫn cố định
