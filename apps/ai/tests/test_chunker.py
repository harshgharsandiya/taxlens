from pathlib import Path

from app.ingestion.chunker import chunk_pages, make_chunk_id
from app.ingestion.loader import SourceDocument
from app.ingestion.parser import PageText


def test_chunker_detects_chapter_and_sections() -> None:
    """Chunker detects Chapter and Section headings and builds contextual headers."""
    doc = SourceDocument(
        path=Path("cgst_act_2017.pdf"),
        act="CGST",
        doc_type="act",
        source_url="https://www.cbic-gst.gov.in/",
    )
    pages = [
        PageText(
            page_number=12,
            text=(
                "CHAPTER V - INPUT TAX CREDIT\n"
                "16. Eligibility and conditions for taking input tax credit.\n"
                "(1) Every registered person shall be entitled to take credit of input tax.\n"
                "(2) Notwithstanding anything contained in this section, no registered person "
                "shall be entitled to the credit of any input tax in respect of any supply.\n"
                "17. Apportionment of credit and blocked credits.\n"
                "(1) Where the goods or services are used partly for business purposes, "
                "the amount of credit shall be restricted to so much of the input tax."
            ),
        )
    ]
    chunks, failed = chunk_pages(pages, doc)
    assert failed == 0
    assert len(chunks) == 2
    assert chunks[0].section == "16"
    assert chunks[0].chapter == "V (INPUT TAX CREDIT)"
    assert "CGST Act > Ch. V (INPUT TAX CREDIT) > Sec 16:" in chunks[0].contextual_header
    assert chunks[1].section == "17"


def test_chunker_splits_oversized_section_with_limit() -> None:
    """Sections exceeding max_tokens are split while respecting size limits."""
    doc = SourceDocument(path=Path("cgst_rules_2017.pdf"), act="CGST", doc_type="rule")
    long_sub1 = "(1) " + " ".join(["credit"] * 250)
    long_sub2 = "(2) " + " ".join(["invoice"] * 250)
    pages = [
        PageText(
            page_number=5,
            text=(
                "CHAPTER V - INPUT TAX CREDIT\n"
                "Rule 36: Documentary requirements\n"
                f"{long_sub1}\n{long_sub2}"
            ),
        )
    ]
    chunks, failed = chunk_pages(pages, doc, max_tokens=400, overlap_tokens=50)
    assert failed == 0
    assert len(chunks) >= 2
    for chunk in chunks:
        assert chunk.rule == "36"
        assert chunk.token_count <= 480


def test_chunk_id_is_deterministic() -> None:
    """Identical inputs always produce the exact same chunk_id."""
    cid1 = make_chunk_id("cgst.pdf", "act", "16", None, 0, "Every registered person...")
    cid2 = make_chunk_id("cgst.pdf", "act", "16", None, 0, "Every registered person...")
    assert cid1 == cid2
