"""CLI entrypoint for `make ingest`."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "ai"))

from app.core.logging import setup_logging
from app.ingestion.pipeline import ingest_directory


def main() -> None:
    """Run ingestion on data/raw and emit JSON summary to stdout."""
    setup_logging("INFO")
    stats = ingest_directory(raw_dir=ROOT / "data" / "raw")
    sys.stdout.write(
        json.dumps(
            {
                "docs": stats.docs,
                "chunks": stats.chunks,
                "avg_tokens": stats.avg_tokens,
                "failed_chunks": stats.failed_chunks,
                "time_taken_ms": stats.time_taken_ms,
            }
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
