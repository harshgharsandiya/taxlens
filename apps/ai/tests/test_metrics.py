from eval.metrics.retrieval import (
    hit_rate_at_k,
    mrr,
    ndcg_at_k,
    percentile,
    recall_at_k,
)


def test_recall_and_hit_rate() -> None:
    """Verify Recall@k and Hit Rate@k on known inputs."""
    retrieved = ["c1", "c2", "c3", "c4", "c5"]
    gold = ["c2", "c6"]
    assert recall_at_k(retrieved, gold, 5) == 0.5
    assert recall_at_k(retrieved, gold, 1) == 0.0
    assert hit_rate_at_k(retrieved, gold, 5) == 1.0
    assert hit_rate_at_k(retrieved, gold, 1) == 0.0


def test_mrr_known_ranks() -> None:
    """Verify MRR returns reciprocal of first matching rank."""
    assert mrr(["c1", "c2", "c3"], ["c2"]) == 0.5
    assert mrr(["c1", "c2", "c3"], ["c1"]) == 1.0
    assert mrr(["c1", "c2", "c3"], ["c9"]) == 0.0


def test_ndcg_at_k_known_values() -> None:
    """Verify nDCG@k equals 1.0 for ideal ranking and 0.0 when no match."""
    assert ndcg_at_k(["c1", "c2", "c3"], ["c1", "c2"], 5) == 1.0
    assert ndcg_at_k(["c9", "c8"], ["c1"], 5) == 0.0


def test_percentile_p50_p95() -> None:
    """Verify percentile calculation on sorted/unsorted values."""
    vals = [10.0, 20.0, 30.0, 40.0, 50.0]
    assert percentile(vals, 50) == 30.0
    assert percentile(vals, 95) == 48.0
    assert percentile([], 50) == 0.0
