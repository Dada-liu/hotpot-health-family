"""M5: 逐项确认记录、会话纪元、问答 trace。

Revision ID: 0007_review_session_trace
Revises: 0006_audit_log
Create Date: 2026-12-04
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007_review_session_trace"
down_revision: str | Sequence[str] | None = "0006_audit_log"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "app_user",
        sa.Column("session_epoch", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("lab_result", sa.Column("confirmed_by", sa.String(64), nullable=True))
    op.add_column(
        "lab_result",
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "lab_result",
        sa.Column("original_value", postgresql.JSONB, nullable=True),
    )
    op.create_table(
        "qa_trace",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("household_id", sa.String(64), nullable=False),
        sa.Column("user_id", sa.String(64), nullable=True),
        sa.Column("member_scope", sa.String(64), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("intent", sa.String(32), nullable=False),
        sa.Column("degraded", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column(
            "candidates",
            postgresql.JSONB,
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "citations",
            postgresql.JSONB,
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("qa_trace_household_idx", "qa_trace", ["household_id", "created_at"])


def downgrade() -> None:
    op.drop_index("qa_trace_household_idx", table_name="qa_trace")
    op.drop_table("qa_trace")
    op.drop_column("lab_result", "original_value")
    op.drop_column("lab_result", "confirmed_at")
    op.drop_column("lab_result", "confirmed_by")
    op.drop_column("app_user", "session_epoch")
