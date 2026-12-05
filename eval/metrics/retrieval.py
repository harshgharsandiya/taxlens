import math
from collections.abc import Sequence


def recall_at_k(retrieved_ids: Sequence[str], gold_ids: Sequence[str], k: int) -> float:
    """Fraction of gold_ids present in the top-k retrieved_ids."""
    if not gold_ids or k <= 0:
        return 0.0
    top_k = set(retrieved_ids[:k])
    gold = set(gold_ids)
    return len(top_k & gold) / len(gold)


def hit_rate_at_k(retrieved_ids: Sequence[str], gold_ids: Sequence[str], k: int) -> float:
    """1.0 if at least one gold_id is in the top-k retrieved_ids, else 0.0."""
    if not gold_ids or k <= 0:
        return 0.0
    top_k = set(retrieved_ids[:k])
    return 1.0 if any(gid in top_k for gid in gold_ids) else 0.0


def mrr(retrieved_ids: Sequence[str], gold_ids: Sequence[str]) -> float:
    """Mean Reciprocal Rank for a single query."""
    gold = set(gold_ids)
    for rank, cid in enumerate(retrieved_ids, start=1):
        if cid in gold:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(retrieved_ids: Sequence[str], gold_ids: Sequence[str], k: int) -> float:
    """Binary-relevance Normalized Discounted Cumulative Gain at k."""
    if not gold_ids or k <= 0:
        return 0.0
    gold = set(gold_ids)
    dcg = 0.0
    for rank, cid in enumerate(retrieved_ids[:k], start=1):
        if cid in gold:
            dcg += 1.0 / math.log2(rank + 1)

    ideal_hits = min(len(gold), k)
    idcg = sum(1.0 / math.log2(rank + 1) for rank in range(1, ideal_hits + 1))
    return dcg / idcg if idcg > 0 else 0.0


def percentile(values: Sequence[float], pct: float) -> float:
    """Compute linear-interpolated percentile (0-100) for a sequence of floats."""
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(ordered[0], 2)
    idx = (pct / 100.0) * (len(ordered) - 1)
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return round(ordered[lo], 2)
    frac = idx - lo
    return round(ordered[lo] * (1.0 - frac) + ordered[hi] * frac, 2)
