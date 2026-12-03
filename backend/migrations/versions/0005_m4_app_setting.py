"""M4: per-household model/retrieval settings.

Revision ID: 0005_m4_app_setting
Revises: 0004_m3_vector_index
Create Date: 2026-12-03

app_setting 每家庭至多一行；config JSONB 只存与 env 默认值的差集，
没有行表示全部走 env 默认。revision 用于乐观锁与模型客户端缓存键。
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005_m4_app_setting"
down_revision: str | Sequence[str] | None = "0004_m3_vector_index"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "app_setting",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "household_id",
            sa.String(64),
            sa.ForeignKey("household.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("config", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("revision", sa.Integer, nullable=False, server_default="1"),
        sa.Column("updated_by", sa.String(64), sa.ForeignKey("app_user.id"), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_table("app_setting")
