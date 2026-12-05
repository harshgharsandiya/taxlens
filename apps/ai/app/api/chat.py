import json
import re

from fastapi import APIRouter, HTTPException, status
from pydantic import ValidationError

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.timing import timed_stage
from app.generation.citations import verify_citations
from app.generation.context import build_chat_messages
from app.generation.schema import AnswerOut, ChatMetrics, ChatRequest, ChatResponse
from app.llm.gateway import LLMGateway
from app.retrieval.vector import search

router = APIRouter(tags=["chat"])
logger = get_logger(__name__)


def _strip_json_fences(raw: str) -> str:
    cleaned = raw.strip()
    match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, re.DOTALL)
    if match:
        return match.group(1)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        return cleaned[start : end + 1]
    return cleaned


def _parse_answer(raw: str) -> AnswerOut:
    data = json.loads(_strip_json_fences(raw))
    return AnswerOut.model_validate(data)


@router.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest) -> ChatResponse:
    """Answer a GST query using plain vector search and verified citations."""
    settings = get_settings()
    total_timing: dict[str, float] = {}

    with timed_stage("total_ms", total_timing):
        chunks, ret_timings = search(
            query=req.query,
            top_k=req.top_k,
            filters=req.filters,
            settings=settings,
        )

        gateway = LLMGateway(settings)
        messages = build_chat_messages(req.query, chunks)

        tokens_in = 0
        tokens_out = 0
        gen_timing: dict[str, float] = {}

        with timed_stage("generate_ms", gen_timing):
            completion = gateway.complete(
                messages=messages,
                model_role="generator_large",
                temperature=0.1,
                max_tokens=1500,
            )
            tokens_in += completion.tokens_in
            tokens_out += completion.tokens_out

            try:
                parsed = _parse_answer(completion.content)
            except (json.JSONDecodeError, ValidationError) as exc:
                logger.warning(
                    "answer_json_repair_retry",
                    extra={"extra_fields": {"error": str(exc)}},
                )
                repair_messages = [
                    *messages,
                    {"role": "assistant", "content": completion.content},
                    {
                        "role": "user",
                        "content": (
                            f"Your output was invalid JSON/schema ({exc}). "
                            "Return ONLY valid JSON matching AnswerOut."
                        ),
                    },
                ]
                repair = gateway.complete(
                    messages=repair_messages,
                    model_role="generator_large",
                    temperature=0.0,
                    max_tokens=1500,
                )
                tokens_in += repair.tokens_in
                tokens_out += repair.tokens_out
                try:
                    parsed = _parse_answer(repair.content)
                except (json.JSONDecodeError, ValidationError) as repair_exc:
                    raise HTTPException(
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        detail=f"Generator returned invalid JSON after repair: {repair_exc}",
                    ) from repair_exc

        verified_citations, _ = verify_citations(parsed.citations, chunks)

    metrics = ChatMetrics(
        embed_ms=ret_timings.get("embed_ms", 0.0),
        retrieve_ms=ret_timings.get("retrieve_ms", 0.0),
        generate_ms=gen_timing.get("generate_ms", 0.0),
        total_ms=total_timing.get("total_ms", 0.0),
        tokens_in=tokens_in,
        tokens_out=tokens_out,
    )

    return ChatResponse(
        answer=parsed.answer,
        confidence=parsed.confidence,
        citations=verified_citations,
        follow_up_questions=parsed.follow_up_questions,
        requires_professional_review=parsed.requires_professional_review,
        out_of_scope=parsed.out_of_scope,
        metrics=metrics,
    )
