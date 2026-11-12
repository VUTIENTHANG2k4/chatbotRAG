from __future__ import annotations

import json
import time
from typing import AsyncIterator, Dict

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from app.core.logging import get_logger
from app.core.ratelimit import rate_limit
from app.schemas.chat import ChatRequest, ChatResponse
from app.core.config import settings
from app.services.rag import ask, ask_stream_async, is_looping, is_refusal, remember_answer
from app.services.vectorstore import get_collection_stats

router = APIRouter(prefix="/chat", tags=["chat"], dependencies=[Depends(rate_limit)])
logger = get_logger(__name__)


def _ensure_indexed():
    if get_collection_stats()["total_chunks"] == 0:
        raise HTTPException(
            status_code=409,
            detail="Chưa có tài liệu nào được nạp. Vui lòng upload tài liệu trước.",
        )


_BUSY_MARKERS = ("503", "unavailable", "high demand", "429", "quota", "rate limit")
# Hugging Face Inference answers 402 when the account runs out of credits.
_OUT_OF_CREDIT_MARKERS = ("402", "no remaining credits", "payment required")


def _upstream_error(e: Exception) -> tuple[int, str]:
    """Map a provider failure to a safe (status, message); details stay in the log."""
    text = str(e).lower()
    if any(m in text for m in _OUT_OF_CREDIT_MARKERS):
        return 503, "Dịch vụ AI tạm thời không khả dụng. Vui lòng thử lại sau."
    if any(m in text for m in _BUSY_MARKERS):
        return 503, "Dịch vụ AI đang quá tải. Vui lòng thử lại sau ít phút."
    return 500, "Không thể xử lý câu hỏi lúc này. Vui lòng thử lại sau."


def _build_filter_metadata(req: ChatRequest) -> Dict[str, str]:
    filter_metadata: Dict[str, str] = {}
    if req.filter_doc_type:
        filter_metadata["doc_type"] = req.filter_doc_type
    if req.filter_year:
        filter_metadata["year"] = req.filter_year
    return filter_metadata


@router.post("", response_model=ChatResponse)
def chat(req: ChatRequest) -> ChatResponse:
    """Synchronous Q&A — returns full answer + sources in one response."""
    _ensure_indexed()

    started = time.perf_counter()
    try:
        result = ask(
            question=req.question,
            top_k=req.top_k,
            chat_history=[m.model_dump() for m in req.chat_history],
            filter_metadata=_build_filter_metadata(req),
            audience=req.audience,
        )
    except Exception as e:
        logger.exception("Chat failed")
        status, message = _upstream_error(e)
        raise HTTPException(status_code=status, detail=message)

    logger.info("chat timing: total=%.2fs mode=%s chars=%d",
                time.perf_counter() - started, result.get("mode"), len(result.get("answer", "")))
    return ChatResponse(**result)


@router.post("/stream")
async def chat_stream(req: ChatRequest):
    """Streaming Q&A using Server-Sent Events (SSE).

    Event types:
      - mode    : "rag" | "article" | "refusal", first; sent again as "refusal"
                  after the answer when the LLM itself refused
      - token   : a chunk of the LLM-generated answer
      - sources : JSON array of source citations, after the answer; empty when
                  the answer is the standard refusal
      - guide   : role card (where a worker gets help, an employer's procedure)
                  or null; null on a refusal
      - done    : end of stream
      - error   : error message
    """
    _ensure_indexed()

    async def event_generator() -> AsyncIterator[bytes]:
        history = [m.model_dump() for m in req.chat_history]
        filters = _build_filter_metadata(req)
        started = time.perf_counter()
        first_token = None
        try:
            stream, sources, mode, guide = await ask_stream_async(
                question=req.question,
                top_k=req.top_k,
                chat_history=history,
                filter_metadata=filters,
                audience=req.audience,
            )
            retrieved = time.perf_counter()
            yield _sse("mode", json.dumps(mode))

            answer = []
            stopped = False
            deadline = time.monotonic() + settings.llm_timeout_s
            async for token in stream:
                if token:
                    if first_token is None:
                        first_token = time.perf_counter()
                    answer.append(token)
                    yield _sse("token", json.dumps(token, ensure_ascii=False))
                # Stop a model that loops or runs past the time limit; the
                # output cap (llm_max_tokens) bounds the rest.
                if len(answer) % 20 == 0 and (time.monotonic() > deadline or is_looping("".join(answer))):
                    logger.warning("Stopped generation: %s", "timeout" if time.monotonic() > deadline else "loop")
                    stopped = True
                    break

            text = "".join(answer)
            if mode == "rag" and is_refusal(text):
                sources, guide, mode = [], None, "refusal"
                yield _sse("mode", json.dumps("refusal"))
            if not stopped:
                remember_answer(req.question, req.top_k, history, filters, req.audience,
                                text, sources, mode, guide)
            logger.info(
                "chat timing: retrieve=%.2fs ttft=%.2fs total=%.2fs mode=%s chars=%d stopped=%s",
                retrieved - started,
                (first_token or time.perf_counter()) - started,
                time.perf_counter() - started, mode, len(text), stopped,
            )
            yield _sse("sources", json.dumps(sources, ensure_ascii=False))
            yield _sse("guide", json.dumps(guide, ensure_ascii=False))

            yield _sse("done", "{}")
        except Exception as e:
            logger.exception("Stream failed")
            _, message = _upstream_error(e)
            yield _sse("error", json.dumps({"message": message}, ensure_ascii=False))

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


def _sse(event: str, data: str) -> bytes:
    """Format a single Server-Sent Event."""
    return f"event: {event}\ndata: {data}\n\n".encode("utf-8")
