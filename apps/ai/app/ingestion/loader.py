from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class SourceDocument:
    """Metadata for a raw GST PDF file."""

    path: Path
    act: str
    doc_type: str
    source_url: str | None = None
    effective_date: str | None = None


def infer_document_metadata(pdf_path: Path) -> SourceDocument:
    """Infer GST act and doc_type from the PDF filename."""
    name = pdf_path.stem.lower()
    if "igst" in name:
        act = "IGST"
    elif "utgst" in name:
        act = "UTGST"
    elif "cgst" in name:
        act = "CGST"
    else:
        act = "GST"

    if "rule" in name:
        doc_type = "rule"
    elif "circular" in name:
        doc_type = "circular"
    elif "notification" in name or "notif" in name:
        doc_type = "notification"
    else:
        doc_type = "act"

    return SourceDocument(
        path=pdf_path,
        act=act,
        doc_type=doc_type,
        source_url="https://www.cbic-gst.gov.in/",
    )


def discover_pdfs(raw_dir: Path) -> list[SourceDocument]:
    """Discover all PDFs in raw_dir sorted by filename."""
    if not raw_dir.exists():
        return []
    pdfs = sorted(raw_dir.rglob("*.pdf"))
    return [infer_document_metadata(p) for p in pdfs]
