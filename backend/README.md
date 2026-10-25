# Backend — Legal RAG API

FastAPI backend for the Vietnamese Legal-Document RAG system.
Defaults to **fully local** stack: Ollama (LLM) + HuggingFace `vietnamese-sbert` (embeddings) + Qdrant local + BM25.

## Tech stack

- **FastAPI** + Uvicorn
- **LangChain** orchestration
- **Qdrant** (file-based local mode) — vector DB
- **rank-bm25** — keyword search
- **Reciprocal Rank Fusion (RRF)** — hybrid search
- **Ollama** — local LLM (`qwen2.5:7b` by default)
- **HuggingFace `keepitreal/vietnamese-sbert`** — Vietnamese embedding (768-dim)

## Folder layout

```
backend/
├── app/
│   ├── main.py                # FastAPI entrypoint
│   ├── api/routes/            # REST endpoints (health, documents, chat)
│   ├── core/                  # config + logging
│   ├── schemas/               # Pydantic request/response models
│   ├── services/              # RAG / hybrid search / ingestion / LLM
│   └── utils/                 # text helpers
├── data/                      # uploaded raw documents
├── storage/
│   ├── vector_db/             # Qdrant local files (auto)
│   └── bm25_index/            # BM25 pickle (auto)
├── requirements.txt
├── Dockerfile
└── .env.example
```

## Setup (local dev)

### 1. Install Ollama and pull a model

```bash
# https://ollama.com/download
ollama pull qwen2.5:7b
ollama serve   # runs on http://localhost:11434
```

### 2. Install Python deps

```bash
cd backend
python -m venv .venv
.\.venv\Scripts\activate    # Windows
# source .venv/bin/activate # Linux/Mac
pip install -r requirements.txt
```

### 3. Configure environment

```bash
copy .env.example .env       # Windows
# cp .env.example .env       # Linux/Mac
```

### 4. Run the server

```bash
uvicorn app.main:app --reload --port 8000
```

API docs: <http://localhost:8000/docs>

### 5. Run the tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

Tests use a small in-memory corpus and no LLM. `test_real_index_catalog`
also checks the real index when `build/hf-space` exists
(`python scripts/stage_hf_space.py --out ../build/hf-space`).

## API endpoints

| Method | Path                          | Description                              |
|--------|-------------------------------|------------------------------------------|
| GET    | `/api/v1/health`              | Service health + index stats             |
| GET    | `/api/v1/health/llm`          | Check Ollama connectivity                |
| GET    | `/api/v1/documents`           | List indexed documents                   |
| POST   | `/api/v1/documents/upload`    | Upload one or more files (PDF/DOCX/TXT)  |
| DELETE | `/api/v1/documents/{source}`  | Remove a document from the index         |
| POST   | `/api/v1/chat`                | Synchronous Q&A (returns full answer)    |
| POST   | `/api/v1/chat/stream`         | Streaming Q&A via Server-Sent Events     |
| GET    | `/api/v1/articles`            | Table of contents: chapters, article titles, missing numbers |
| GET    | `/api/v1/articles/{n}`        | Whole text of Điều n (404 with a reason if absent) |

Chat requests take an optional `audience`: `worker` (người lao động) or
`employer` (doanh nghiệp/HR); without it the answer is neutral between both
sides. The role changes the prompt, adds the articles that role needs for the
topic (a worker asking about unpaid wages also gets Điều 187 and 190; an
employer asking about discipline gets Điều 122 and 123) and returns a `guide`:
a fixed card, not written by the LLM, with where a worker can get help or the
steps and document contents an employer must follow. Each line of a card names
its article; `tests/test_role_guide.py` checks the facts against the text
(`app/services/role_guide.py`).

Before searching, the question is written the way the law is
(`app/services/query_normalize.py`): abbreviations are spelled out (NLĐ, HĐLĐ,
BHXH, ko, đc) and a question typed with no diacritics gets them back from the
indexed text's own word pairs. In a conversation, the search runs on the
question and on the previous question plus the question, merged by reciprocal
rank, so "Còn vào ngày lễ thì sao?" keeps its context. Evaluation scripts for
these are in `docs/eval/` (`eval_routing.py`, `eval_multiturn.py`,
`eval_robustness.py`).

A question that only names an article ("Điều 35 nói gì?") returns that
article's text without calling the LLM; the response has `mode: "article"`
(otherwise `"rag"` or `"refusal"`).

## Streaming response format (SSE)

The `/chat/stream` endpoint emits these events, in this order. When the LLM
itself refuses, a second `mode` event with `"refusal"` follows the tokens, and
sources are empty and guide is null:

```
event: mode
data: "rag"

event: token
data: "Theo "

event: token
data: "Bộ luật "

event: sources
data: [{"label": "...", "snippet": "...", "dieu": "35", ...}, ...]

event: guide
data: {"key": "worker_help", "title": "...", "items": [{"text": "...", "dieu": 190}], "note": "..."}

event: done
data: {}
```

## Notes

- The first call may take a while as `sentence-transformers` downloads the embedding model.
- Qdrant runs in **local file-based mode** (no separate server). For higher load, switch to the Qdrant server.
- To enable cloud LLMs, uncomment `langchain-openai` / `langchain-google-genai` in `requirements.txt` and set `LLM_PROVIDER=openai` (or `gemini`) in `.env`.
