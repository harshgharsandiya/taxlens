import hashlib
import re
from dataclasses import dataclass

from app.core.logging import get_logger
from app.ingestion.loader import SourceDocument
from app.ingestion.parser import PageText

logger = get_logger(__name__)

_CHAPTER_RE = re.compile(
    r"^(?:CHAPTER|Chapter)\s+([IVXLCDM]+|\d+)\b(?:\s*[-–:.]?\s*(.*))?$"
)
_SECTION_RE = re.compile(
    r"^(?:Section\s+(\d+[A-Z]?)\b(?:\s*[-–:.]?\s*(.*))?|(\d+[A-Z]?)\.\s+([A-Z][^\n]{2,140}))$"
)
_RULE_RE = re.compile(
    r"^(?:Rule\s+(\d+[A-Z]?)\b(?:\s*[-–:.]?\s*(.*))?|(\d+[A-Z]?)\.\s+([A-Z][^\n]{2,140}))$"
)
_SUBSECTION_RE = re.compile(r"^\((\d+[A-Za-z]?)\)\s+")


@dataclass(frozen=True)
class ChunkData:
    """Structured chunk ready for embedding and persistence."""

    chunk_id: str
    act: str
    chapter: str | None
    section: str | None
    rule: str | None
    doc_type: str
    effective_date: str | None
    source_file: str
    source_url: str | None
    page_start: int
    page_end: int
    token_count: int
    contextual_header: str
    text: str

    @property
    def embedding_text(self) -> str:
        """Return text prefixed with contextual header for embedding."""
        return f"{self.contextual_header}\n{self.text}"


def estimate_tokens(text: str) -> int:
    """Estimate token count from word count (~1.33 tokens per word)."""
    words = len(text.split())
    return max(1, (words * 4 + 2) // 3) if words > 0 else 0


def make_chunk_id(
    source_file: str,
    doc_type: str,
    section: str | None,
    rule: str | None,
    split_index: int,
    text: str,
    page_start: int = 0,
) -> str:
    """Compute a deterministic chunk ID."""
    seed = (
        f"{source_file}|{doc_type}|{section or ''}|{rule or ''}|"
        f"{page_start}|{split_index}|{text}"
    )
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()[:24]


def _build_header(
    act: str,
    doc_type: str,
    chapter: str | None,
    section: str | None,
    rule: str | None,
    title: str | None,
) -> str:
    doc_label = f"{act} {'Rules' if doc_type == 'rule' else doc_type.title()}"
    parts = [doc_label]
    if chapter:
        parts.append(f"Ch. {chapter}")
    if section:
        sec_part = f"Sec {section}"
        if title:
            sec_part = f"{sec_part}: {title.strip(' .—-')}"
        parts.append(sec_part)
    elif rule:
        rule_part = f"Rule {rule}"
        if title:
            rule_part = f"{rule_part}: {title.strip(' .—-')}"
        parts.append(rule_part)
    return " > ".join(parts)


def _split_large_block(text: str, max_tokens: int, overlap_tokens: int) -> list[str]:
    """Split an oversized section at subsection or word boundaries with overlap."""
    if estimate_tokens(text) <= max_tokens:
        return [text]

    lines = text.splitlines()
    sub_blocks: list[str] = []
    current: list[str] = []

    for line in lines:
        if _SUBSECTION_RE.match(line.strip()) and current:
            sub_blocks.append("\n".join(current).strip())
            current = [line]
        else:
            current.append(line)
    if current:
        sub_blocks.append("\n".join(current).strip())

    # If subsections didn't break it small enough, fall back to word windows
    chunks: list[str] = []
    buffer_words: list[str] = []
    max_words = max(50, (max_tokens * 3) // 4)
    overlap_words = max(0, (overlap_tokens * 3) // 4)

    for block in sub_blocks:
        block_words = block.split()
        if len(block_words) > max_words:
            if buffer_words:
                chunks.append(" ".join(buffer_words))
                buffer_words = buffer_words[-overlap_words:] if overlap_words else []
            start = 0
            step = max(1, max_words - overlap_words)
            while start < len(block_words):
                end = min(len(block_words), start + max_words)
                chunks.append(" ".join(block_words[start:end]))
                if end == len(block_words):
                    break
                start += step
        elif len(buffer_words) + len(block_words) > max_words and buffer_words:
            chunks.append(" ".join(buffer_words))
            tail = buffer_words[-overlap_words:] if overlap_words else []
            buffer_words = tail + block_words
        else:
            buffer_words.extend(block_words)

    if buffer_words:
        chunks.append(" ".join(buffer_words))

    return [c.strip() for c in chunks if c.strip()]


@dataclass
class _SectionBuffer:
    chapter: str | None
    section: str | None
    rule: str | None
    title: str | None
    page_start: int
    page_end: int
    lines: list[str]


def chunk_pages(
    pages: list[PageText],
    doc: SourceDocument,
    max_tokens: int = 800,
    overlap_tokens: int = 100,
) -> tuple[list[ChunkData], int]:
    """Split extracted PDF pages into structure-aware chunks.

    Returns (chunks, failed_count).
    """
    if not pages:
        return [], 0

    is_rule_doc = doc.doc_type == "rule"
    heading_re = _RULE_RE if is_rule_doc else _SECTION_RE

    buffers: list[_SectionBuffer] = []
    current_chapter: str | None = None
    active: _SectionBuffer | None = None

    for page in pages:
        for raw_line in page.text.splitlines():
            line = raw_line.strip()
            if not line:
                if active is not None:
                    active.lines.append("")
                continue

            chap_match = _CHAPTER_RE.match(line)
            if chap_match:
                chap_num = chap_match.group(1)
                chap_title = (chap_match.group(2) or "").strip()
                current_chapter = f"{chap_num} ({chap_title})" if chap_title else chap_num
                continue

            head_match = heading_re.match(line)
            if head_match:
                if active is not None:
                    buffers.append(active)
                num = head_match.group(1) or head_match.group(3)
                title = head_match.group(2) or head_match.group(4)
                active = _SectionBuffer(
                    chapter=current_chapter,
                    section=None if is_rule_doc else num,
                    rule=num if is_rule_doc else None,
                    title=title,
                    page_start=page.page_number,
                    page_end=page.page_number,
                    lines=[line],
                )
                continue

            if active is None:
                active = _SectionBuffer(
                    chapter=current_chapter,
                    section=None,
                    rule=None,
                    title=None,
                    page_start=page.page_number,
                    page_end=page.page_number,
                    lines=[line],
                )
            else:
                active.page_end = page.page_number
                active.lines.append(line)

    if active is not None:
        buffers.append(active)

    chunks: list[ChunkData] = []
    failed_count = 0

    for buf in buffers:
        body = "\n".join(buf.lines).strip()
        if len(body) < 20:
            failed_count += 1
            logger.warning(
                "chunk_skipped_too_short",
                extra={
                    "extra_fields": {
                        "file": doc.path.name,
                        "section": buf.section,
                        "rule": buf.rule,
                        "page_start": buf.page_start,
                        "length": len(body),
                    }
                },
            )
            continue

        header = _build_header(
            act=doc.act,
            doc_type=doc.doc_type,
            chapter=buf.chapter,
            section=buf.section,
            rule=buf.rule,
            title=buf.title,
        )
        pieces = _split_large_block(body, max_tokens=max_tokens, overlap_tokens=overlap_tokens)
        for idx, piece in enumerate(pieces):
            chunk_id = make_chunk_id(
                source_file=doc.path.name,
                doc_type=doc.doc_type,
                section=buf.section,
                rule=buf.rule,
                split_index=idx,
                text=piece,
                page_start=buf.page_start,
            )
            chunks.append(
                ChunkData(
                    chunk_id=chunk_id,
                    act=doc.act,
                    chapter=buf.chapter,
                    section=buf.section,
                    rule=buf.rule,
                    doc_type=doc.doc_type,
                    effective_date=doc.effective_date,
                    source_file=doc.path.name,
                    source_url=doc.source_url,
                    page_start=buf.page_start,
                    page_end=buf.page_end,
                    token_count=estimate_tokens(piece),
                    contextual_header=header,
                    text=piece,
                )
            )

    return chunks, failed_count
