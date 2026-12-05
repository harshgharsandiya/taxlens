from app.generation.citations import verify_citations
from app.generation.schema import AnswerOut, Citation
from app.retrieval.vector import RetrievedChunk


def _sample_chunks() -> list[RetrievedChunk]:
    return [
        RetrievedChunk(
            chunk_id="chunk_sec16_1",
            text=(
                "Every registered person shall, subject to such conditions and restrictions "
                "as may be prescribed, be entitled to take credit of input tax charged on any "
                "supply of goods or services to him."
            ),
            score=0.91,
            source_file="cgst_act_2017.pdf",
            act="CGST",
            doc_type="act",
            section="16",
        )
    ]


def test_verify_citations_keeps_valid_exact_and_fuzzy_quotes() -> None:
    """Valid citations with exact or whitespace-normalized quotes are kept."""
    chunks = _sample_chunks()
    citations = [
        Citation(
            id=1,
            chunk_id="chunk_sec16_1",
            source="cgst_act_2017.pdf",
            section="Section 16",
            quote="entitled to take credit of input tax charged on any supply",
        )
    ]
    verified, dropped = verify_citations(citations, chunks)
    assert len(verified) == 1
    assert dropped == []


def test_verify_citations_drops_missing_chunk_and_fabricated_quote() -> None:
    """Citations with unknown chunk_id or fabricated quote are dropped."""
    chunks = _sample_chunks()
    citations = [
        Citation(
            id=1,
            chunk_id="nonexistent_chunk",
            source="cgst_act_2017.pdf",
            section="Section 16",
            quote="entitled to take credit",
        ),
        Citation(
            id=2,
            chunk_id="chunk_sec16_1",
            source="cgst_act_2017.pdf",
            section="Section 16",
            quote="this quote does not appear anywhere in the section text at all",
        ),
    ]
    verified, dropped = verify_citations(citations, chunks)
    assert verified == []
    assert dropped == [1, 2]


def test_answer_out_schema_validation() -> None:
    """AnswerOut validates structured JSON payload."""
    out = AnswerOut(
        answer="Input tax credit is available under Section 16 [1].",
        confidence="high",
        citations=[],
        follow_up_questions=["What are blocked credits under Section 17(5)?"],
        requires_professional_review=False,
        out_of_scope=False,
    )
    assert out.confidence == "high"
    assert out.out_of_scope is False
