"""M5: 审计表。

Revision ID: 0006_audit_log
Revises: 0005_m4_app_setting
Create Date: 2026-12-03

审计只记动作与对象 id，不记正文、姓名、数值。两个实装差异：
- household_id 允许 NULL：未知邮箱的失败登录没有可归属的家庭；
- ip 用 text(45) 而不是 inet：测试客户端主机名不是合法 inet 字面量。
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006_audit_log"
down_revision: str | Sequence[str] | None = "0005_m4_app_setting"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "audit_log",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("household_id", sa.String(64), nullable=True),
        sa.Column("actor_id", sa.String(64), nullable=True),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("target_type", sa.String(32), nullable=True),
        sa.Column("target_id", sa.String(64), nullable=True),
        sa.Column("detail", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("ip", sa.String(45), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("audit_action_idx", "audit_log", ["action", "created_at"])
    op.create_index("audit_household_idx", "audit_log", ["household_id", "created_at"])


def downgrade() -> None:
    op.drop_index("audit_household_idx", table_name="audit_log")
    op.drop_index("audit_action_idx", table_name="audit_log")
    op.drop_table("audit_log")
