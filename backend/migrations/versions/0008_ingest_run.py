"""M5: 解析质量记录 ingest_run。

Revision ID: 0008_ingest_run
Revises: 0007_review_session_trace
Create Date: 2026-12-04
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_ingest_run"
down_revision: str | Sequence[str] | None = "0007_review_session_trace"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ingest_run",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "document_id",
            sa.String(64),
            sa.ForeignKey("document.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("household_id", sa.String(64), nullable=False),
        sa.Column("parser", sa.String(32), nullable=True),
        sa.Column("parser_version", sa.String(32), nullable=True),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("char_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("lab_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("avg_confidence", sa.Float(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_code", sa.String(40), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ingest_run_doc_idx", "ingest_run", ["document_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ingest_run_doc_idx", table_name="ingest_run")
    op.drop_table("ingest_run")
