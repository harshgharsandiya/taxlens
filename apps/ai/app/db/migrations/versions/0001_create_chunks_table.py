"""create chunks table

Revision ID: 0001_create_chunks
Revises:
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001_create_chunks"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "chunks",
        sa.Column("chunk_id", sa.String(length=64), primary_key=True),
        sa.Column("act", sa.String(length=64), nullable=False),
        sa.Column("chapter", sa.String(length=128), nullable=True),
        sa.Column("section", sa.String(length=64), nullable=True),
        sa.Column("rule", sa.String(length=64), nullable=True),
        sa.Column("doc_type", sa.String(length=32), nullable=False),
        sa.Column("effective_date", sa.String(length=32), nullable=True),
        sa.Column("source_file", sa.String(length=255), nullable=False),
        sa.Column("source_url", sa.String(length=512), nullable=True),
        sa.Column("page_start", sa.Integer(), nullable=False),
        sa.Column("page_end", sa.Integer(), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=False),
        sa.Column("contextual_header", sa.Text(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_chunks_act", "chunks", ["act"])
    op.create_index("ix_chunks_section", "chunks", ["section"])
    op.create_index("ix_chunks_rule", "chunks", ["rule"])
    op.create_index("ix_chunks_doc_type", "chunks", ["doc_type"])


def downgrade() -> None:
    op.drop_index("ix_chunks_doc_type", table_name="chunks")
    op.drop_index("ix_chunks_rule", table_name="chunks")
    op.drop_index("ix_chunks_section", table_name="chunks")
    op.drop_index("ix_chunks_act", table_name="chunks")
    op.drop_table("chunks")
