import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import wraps
from typing import ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")


@dataclass
class StageTimings:
    """Mutable collector for per-stage latency measurements in milliseconds."""

    stages_ms: dict[str, float] = field(default_factory=dict)

    def record(self, stage: str, elapsed_ms: float) -> None:
        """Record or accumulate elapsed milliseconds for a stage."""
        self.stages_ms[stage] = round(self.stages_ms.get(stage, 0.0) + elapsed_ms, 2)

    def get(self, stage: str, default: float = 0.0) -> float:
        """Return recorded latency for a stage."""
        return self.stages_ms.get(stage, default)


@contextmanager
def timed_stage(
    stage: str,
    collector: StageTimings | dict[str, float] | None = None,
) -> Generator[dict[str, float], None, None]:
    """Context manager that measures elapsed ms for a pipeline stage."""
    result: dict[str, float] = {"ms": 0.0}
    start = time.perf_counter()
    try:
        yield result
    finally:
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
        result["ms"] = elapsed_ms
        if isinstance(collector, StageTimings):
            collector.record(stage, elapsed_ms)
        elif isinstance(collector, dict):
            collector[stage] = elapsed_ms


def measure_time(stage: str) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """Decorator that attaches execution time in ms to a StageTimings kwarg if provided."""

    def decorator(func: Callable[P, R]) -> Callable[P, R]:
        @wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            timings = kwargs.get("timings")
            collector = timings if isinstance(timings, StageTimings | dict) else None
            with timed_stage(stage, collector):
                return func(*args, **kwargs)

        return wrapper

    return decorator
