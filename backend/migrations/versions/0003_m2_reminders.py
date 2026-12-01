"""M2: reminders (rule/occurrence/delivery) and conversations.

Revision ID: 0003_m2_reminders
Revises: 0002_m1_ingest
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0003_m2_reminders"
down_revision = "0002_m1_ingest"
branch_labels = None
depends_on = None

REMINDER_KINDS = "('medication','followup','exam','vaccine','custom')"
REMINDER_STATUS = "('proposed','active','paused','ended')"
OCC_STATUS = "('pending','sent','done','skipped','snoozed','missed','failed')"
CHANNELS = "('inapp','webpush','email')"


def upgrade() -> None:
    op.create_table(
        "reminder",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("household_id", sa.String(64), nullable=False),
        sa.Column(
            "member_id",
            sa.String(64),
            sa.ForeignKey("member.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(16), nullable=False, server_default="custom"),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("rrule", sa.String(300), nullable=False),
        sa.Column("dtstart", sa.DateTime(timezone=True), nullable=False),
        sa.Column("timezone", sa.String(64), nullable=False, server_default="Asia/Shanghai"),
        sa.Column("rrule_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source", sa.String(16), nullable=False, server_default="user"),
        sa.Column(
            "source_document_id",
            sa.String(64),
            sa.ForeignKey("document.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("source_page", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="active"),
        sa.Column("created_by", sa.String(64), sa.ForeignKey("app_user.id"), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(f"kind IN {REMINDER_KINDS}", name="reminder_kind_ck"),
        sa.CheckConstraint(f"status IN {REMINDER_STATUS}", name="reminder_status_ck"),
        sa.CheckConstraint("source IN ('user','agent')", name="reminder_source_ck"),
    )
    op.create_index("reminder_member_idx", "reminder", ["household_id", "member_id", "status"])

    op.create_table(
        "occurrence",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "reminder_id",
            sa.String(64),
            sa.ForeignKey("reminder.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("snooze_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("reminder_id", "due_at", name="occ_reminder_due_uq"),
        sa.CheckConstraint(f"status IN {OCC_STATUS}", name="occ_status_ck"),
    )
    op.create_index(
        "occ_due",
        "occurrence",
        ["status", "due_at"],
        postgresql_where=sa.text("status = 'pending'"),
    )

    op.create_table(
        "delivery",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "occurrence_id",
            sa.String(64),
            sa.ForeignKey("occurrence.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("reminder_id", sa.String(64), nullable=False),
        sa.Column("channel", sa.String(16), nullable=False, server_default="inapp"),
        sa.Column(
            "sent_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.UniqueConstraint("occurrence_id", "channel", name="del_occ_channel_uq"),
        sa.CheckConstraint(f"channel IN {CHANNELS}", name="del_channel_ck"),
    )
    op.create_index("del_read_idx", "delivery", ["read_at", "sent_at"])

    op.create_table(
        "conversation",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("household_id", sa.String(64), nullable=False),
        sa.Column("user_id", sa.String(64), sa.ForeignKey("app_user.id"), nullable=True),
        sa.Column("member_scope", sa.String(64), nullable=False),
        sa.Column("title", sa.String(120), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "last_active",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("conv_scope_idx", "conversation", ["household_id", "member_scope"])

    op.create_table(
        "message",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "conversation_id",
            sa.String(64),
            sa.ForeignKey("conversation.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("content_md", sa.Text(), nullable=False),
        sa.Column("intent", sa.String(32), nullable=True),
        sa.Column("degraded", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("role IN ('user','assistant','system')", name="msg_role_ck"),
    )
    op.create_index("msg_conv_idx", "message", ["conversation_id", "created_at"])


def downgrade() -> None:
    op.drop_index("msg_conv_idx", table_name="message")
    op.drop_table("message")
    op.drop_index("conv_scope_idx", table_name="conversation")
    op.drop_table("conversation")
    op.drop_index("del_read_idx", table_name="delivery")
    op.drop_table("delivery")
    op.drop_index("occ_due", table_name="occurrence")
    op.drop_table("occurrence")
    op.drop_index("reminder_member_idx", table_name="reminder")
    op.drop_table("reminder")
