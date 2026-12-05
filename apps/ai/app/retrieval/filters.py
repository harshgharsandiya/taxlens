from typing import Any

from pydantic import BaseModel


class SearchFilters(BaseModel):
    """Metadata filters for retrieval."""

    act: list[str] | None = None
    doc_type: list[str] | None = None


def build_chroma_where(filters: SearchFilters | None) -> dict[str, Any] | None:
    """Convert SearchFilters into a ChromaDB 'where' filter dictionary."""
    if filters is None:
        return None

    clauses: list[dict[str, Any]] = []
    if filters.act:
        clauses.append({"act": {"$in": filters.act}})
    if filters.doc_type:
        clauses.append({"doc_type": {"$in": filters.doc_type}})

    if not clauses:
        return None
    if len(clauses) == 1:
        return clauses[0]
    return {"$and": clauses}
