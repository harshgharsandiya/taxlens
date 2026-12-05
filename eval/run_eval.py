"""Baseline retrieval evaluation runner for TaxLens."""

import argparse
import json
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "ai"))
sys.path.insert(0, str(ROOT))

from app.core.logging import get_logger, setup_logging
from app.retrieval.vector import RetrievedChunk
from app.retrieval.vector import search as vector_search

from eval.metrics.retrieval import (
    hit_rate_at_k,
    mrr,
    ndcg_at_k,
    percentile,
    recall_at_k,
)

setup_logging("INFO")
logger = get_logger("run_eval")

RetrieverFn = Callable[[str, int], tuple[list[RetrievedChunk], dict[str, float]]]

RETRIEVERS: dict[str, RetrieverFn] = {
    "vector": lambda q, k: vector_search(query=q, top_k=k),
}


def load_golden(path: Path) -> list[dict[str, Any]]:
    """Load non-empty JSONL items from golden dataset."""
    if not path.exists():
        return []
    items: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped:
            items.append(json.loads(stripped))
    return items


def run_evaluation(
    mode: str,
    dataset_path: Path = ROOT / "eval" / "datasets" / "golden.jsonl",
    reports_dir: Path = ROOT / "eval" / "reports",
    top_k: int = 10,
) -> dict[str, Any]:
    """Run retrieval evaluation for the selected mode and write JSON + MD reports."""
    if mode not in RETRIEVERS:
        raise ValueError(f"Unsupported mode '{mode}'. Available: {sorted(RETRIEVERS)}")

    items = load_golden(dataset_path)
    in_scope = [it for it in items if it.get("type") != "out_of_scope" and it.get("gold_chunk_ids")]
    if not in_scope:
        raise RuntimeError(
            f"No evaluable in-scope items with gold_chunk_ids found in {dataset_path}. "
            "Ingest PDFs and run eval/generate_golden.py first."
        )

    retriever = RETRIEVERS[mode]
    recalls_5: list[float] = []
    recalls_10: list[float] = []
    mrrs: list[float] = []
    ndcgs_10: list[float] = []
    hits_5: list[float] = []
    latencies_ms: list[float] = []

    for item in in_scope:
        query = str(item["question"])
        gold_ids = [str(cid) for cid in item["gold_chunk_ids"]]
        chunks, timings = retriever(query, top_k)
        retrieved_ids = [c.chunk_id for c in chunks]

        recalls_5.append(recall_at_k(retrieved_ids, gold_ids, 5))
        recalls_10.append(recall_at_k(retrieved_ids, gold_ids, 10))
        mrrs.append(mrr(retrieved_ids, gold_ids))
        ndcgs_10.append(ndcg_at_k(retrieved_ids, gold_ids, 10))
        hits_5.append(hit_rate_at_k(retrieved_ids, gold_ids, 5))
        latencies_ms.append(timings.get("embed_ms", 0.0) + timings.get("retrieve_ms", 0.0))

    n = len(in_scope)
    summary: dict[str, Any] = {
        "timestamp": datetime.now(UTC).isoformat(),
        "mode": mode,
        "num_queries": n,
        "recall_at_5": round(sum(recalls_5) / n, 4),
        "recall_at_10": round(sum(recalls_10) / n, 4),
        "mrr": round(sum(mrrs) / n, 4),
        "ndcg_at_10": round(sum(ndcgs_10) / n, 4),
        "hit_rate_at_5": round(sum(hits_5) / n, 4),
        "p50_latency_ms": percentile(latencies_ms, 50),
        "p95_latency_ms": percentile(latencies_ms, 95),
    }

    reports_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    json_path = reports_dir / f"{stamp}_{mode}.json"
    md_path = reports_dir / f"{stamp}_{mode}.md"

    json_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    md_lines = [
        f"# TaxLens Eval Report ({mode})",
        "",
        f"- **Timestamp:** {summary['timestamp']}",
        f"- **Queries:** {summary['num_queries']}",
        "",
        "| Metric | Value |",
        "| :--- | :---: |",
        f"| Recall@5 | {summary['recall_at_5']:.4f} |",
        f"| Recall@10 | {summary['recall_at_10']:.4f} |",
        f"| MRR | {summary['mrr']:.4f} |",
        f"| nDCG@10 | {summary['ndcg_at_10']:.4f} |",
        f"| Hit Rate@5 | {summary['hit_rate_at_5']:.4f} |",
        f"| p50 Latency (ms) | {summary['p50_latency_ms']} |",
        f"| p95 Latency (ms) | {summary['p95_latency_ms']} |",
    ]
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    logger.info("eval_complete", extra={"extra_fields": summary})
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Run TaxLens retrieval evaluation.")
    parser.add_argument("--mode", default="vector", choices=sorted(RETRIEVERS))
    parser.add_argument("--top-k", type=int, default=10)
    args = parser.parse_args()
    summary = run_evaluation(mode=args.mode, top_k=args.top_k)
    sys.stdout.write(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    main()
