import json

from app.generation.schema import AnswerOut
from app.retrieval.vector import RetrievedChunk

SYSTEM_PROMPT = """You are TaxLens, an Indian GST compliance assistant.
Rules you MUST follow strictly:
1. Answer ONLY using facts explicitly present in the provided CONTEXT chunks.
2. If the context does not contain enough information to answer, or if the question is not
   about Indian GST, set "out_of_scope": true, state clearly that it is not found in the
   provided GST sources, and leave "citations" empty.
3. NEVER invent section numbers, rule numbers, tax rates, or dates.
4. Use inline markers like [1], [2] in "answer" corresponding to Citation.id.
5. Every Citation MUST copy the exact "chunk_id", "source", "section", "url" from the chunk
   header, and "quote" MUST be a verbatim substring from that chunk's text.
6. Set "requires_professional_review": true for questions involving penalties, notices,
   litigation, or tax-planning advice.
7. Output ONLY valid JSON matching this schema (no markdown fences, no extra prose):
{schema}
"""


def format_context(chunks: list[RetrievedChunk]) -> str:
    """Format retrieved chunks as numbered context blocks for the generator prompt."""
    if not chunks:
        return "(No relevant GST chunks retrieved.)"

    blocks: list[str] = []
    for idx, chunk in enumerate(chunks, start=1):
        sec_label = (
            f"Section {chunk.section}"
            if chunk.section
            else (f"Rule {chunk.rule}" if chunk.rule else "General")
        )
        header = (
            f"[{idx}] chunk_id={chunk.chunk_id} | source={chunk.source_file} "
            f"| section={sec_label} | url={chunk.source_url or 'null'}"
        )
        blocks.append(f"{header}\n{chunk.contextual_header}\n{chunk.text}")
    return "\n\n---\n\n".join(blocks)


def build_chat_messages(query: str, chunks: list[RetrievedChunk]) -> list[dict[str, str]]:
    """Build system and user messages for grounded JSON generation."""
    schema_json = json.dumps(AnswerOut.model_json_schema(), indent=2)
    system = SYSTEM_PROMPT.format(schema=schema_json)
    user = f"CONTEXT:\n{format_context(chunks)}\n\nQUESTION:\n{query}"
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]
