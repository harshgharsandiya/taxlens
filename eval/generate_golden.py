"""Generate 30 candidate golden Q&A items from ingested chunks in Postgres."""

import json
import random
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "ai"))

from app.core.logging import get_logger, setup_logging
from app.db.models import ChunkRecord
from app.db.session import session_scope
from app.llm.gateway import LLMGateway
from sqlalchemy import select

setup_logging("INFO")
logger = get_logger("generate_golden")

PROMPT = """Given this Indian GST legal chunk, generate ONE realistic compliance question
and a short reference answer grounded ONLY in the chunk.
Return ONLY valid JSON: {{"question": "...", "type": "{qtype}", "reference_answer": "..."}}

CHUNK ({header}):
{text}
"""


def generate_candidates(
    output_path: Path = ROOT / "eval" / "datasets" / "golden.jsonl",
    count: int = 30,
) -> int:
    """Sample chunks from Postgres and generate unverified golden Q&A candidates."""
    with session_scope() as session:
        rows = list(session.scalars(select(ChunkRecord)).all())

    if not rows:
        raise RuntimeError("No chunks found in Postgres. Run `make ingest` first.")

    rng = random.Random(42)
    sample_count = min(max(1, count - 3), len(rows))
    sampled = rng.sample(rows, sample_count)

    gateway = LLMGateway()
    qtypes = ["lookup", "conceptual", "multi_section"]
    items: list[dict[str, Any]] = []

    for idx, chunk in enumerate(sampled, start=1):
        qtype = qtypes[(idx - 1) % len(qtypes)]
        msg = PROMPT.format(qtype=qtype, header=chunk.contextual_header, text=chunk.text[:2500])
        try:
            res = gateway.complete(
                messages=[{"role": "user", "content": msg}],
                model_role="generator_large",
                temperature=0.2,
                max_tokens=1024,
            )
            raw = res.content.strip()
            start, end = raw.find("{"), raw.rfind("}")
            parsed = json.loads(raw[start : end + 1])
            items.append(
                {
                    "id": f"q_{idx:03d}",
                    "question": parsed["question"],
                    "type": qtype,
                    "gold_chunk_ids": [chunk.chunk_id],
                    "reference_answer": parsed["reference_answer"],
                    "verified": False,
                }
            )
        except (json.JSONDecodeError, KeyError, RuntimeError, ValueError) as exc:
            logger.warning(
                "golden_item_generation_failed",
                extra={"extra_fields": {"chunk_id": chunk.chunk_id, "error": str(exc)}},
            )

    oos_questions = [
        "Who won the IPL 2024 final?",
        "What is the capital of France?",
        "How do I file a US 1040 federal income tax return?",
    ]
    for offset, oos_q in enumerate(oos_questions, start=len(items) + 1):
        items.append(
            {
                "id": f"q_{offset:03d}",
                "question": oos_q,
                "type": "out_of_scope",
                "gold_chunk_ids": [],
                "reference_answer": "Out of scope: not related to Indian GST.",
                "verified": False,
            }
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        "\n".join(json.dumps(it) for it in items) + "\n",
        encoding="utf-8",
    )
    logger.info("golden_candidates_written", extra={"extra_fields": {"count": len(items)}})
    return len(items)


if __name__ == "__main__":
    generate_candidates()
