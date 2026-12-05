import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import pymupdf  # type: ignore[import-untyped]

from app.core.logging import get_logger

logger = get_logger(__name__)

_PAGE_NUMBER_RE = re.compile(
    r"^\s*(?:page\s+\d+(?:\s+of\s+\d+)?|-\s*\d+\s*-|\[\s*\d+\s*\]|\d{1,4})\s*$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class PageText:
    """Cleaned text extracted from a single PDF page."""

    page_number: int
    text: str


def _clean_page_lines(lines: list[str], repeated_lines: set[str]) -> str:
    cleaned: list[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped:
            cleaned.append("")
            continue
        if stripped in repeated_lines:
            continue
        if _PAGE_NUMBER_RE.match(stripped):
            continue
        cleaned.append(stripped)
    text = "\n".join(cleaned)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def extract_pdf_pages(pdf_path: Path) -> list[PageText]:
    """Extract text per page from a PDF, removing headers, footers, and page numbers."""
    raw_pages: list[tuple[int, list[str]]] = []
    edge_counter: Counter[str] = Counter()

    with pymupdf.open(pdf_path) as doc:
        for idx, page in enumerate(doc, start=1):
            raw_text = page.get_text("text")
            lines = raw_text.splitlines()
            non_empty = [ln.strip() for ln in lines if ln.strip()]
            if non_empty:
                edge_counter[non_empty[0]] += 1
                if len(non_empty) > 1:
                    edge_counter[non_empty[-1]] += 1
            raw_pages.append((idx, lines))

    threshold = max(3, len(raw_pages) // 3)
    repeated_lines = {
        line for line, count in edge_counter.items() if count >= threshold and len(line) <= 120
    }

    pages: list[PageText] = []
    for page_num, lines in raw_pages:
        cleaned = _clean_page_lines(lines, repeated_lines)
        if not cleaned:
            logger.warning(
                "empty_pdf_page_after_cleaning",
                extra={"extra_fields": {"file": pdf_path.name, "page": page_num}},
            )
            continue
        pages.append(PageText(page_number=page_num, text=cleaned))
    return pages
