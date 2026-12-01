"""M1: documents, pages, blocks, chunks, analytes, lab results.

Revision ID: 0002_m1_ingest
Revises: 0001_m0_init
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

from app.ingest.seed import ANALYTES  # 指标词典单一来源

revision = "0002_m1_ingest"
down_revision = "0001_m0_init"
branch_labels = None
depends_on = None


def _ids(prefix: str, code: str) -> str:
    return f"{prefix}_{code}"


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    op.create_table(
        "document",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "household_id",
            sa.String(64),
            sa.ForeignKey("household.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "member_id",
            sa.String(64),
            sa.ForeignKey("member.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("doc_type", sa.String(32), nullable=False, server_default="other"),
        sa.Column("org", sa.String(200)),
        sa.Column("doc_date", sa.Date),
        sa.Column("status", sa.String(24), nullable=False, server_default="uploaded"),
        sa.Column("review_status", sa.String(16), nullable=False, server_default="none"),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("mime", sa.String(64), nullable=False),
        sa.Column("file_path", sa.Text, nullable=False),
        sa.Column("file_size", sa.BigInteger, nullable=False),
        sa.Column("page_count", sa.Integer),
        sa.Column("parser", sa.String(32)),
        sa.Column("parser_version", sa.String(32)),
        sa.Column("document_version", sa.Integer, nullable=False, server_default="1"),
        sa.Column("classify_conf", sa.Float),
        sa.Column("error_code", sa.String(40)),
        sa.Column("uploaded_by", sa.String(64)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
    )
    op.execute(
        "CREATE UNIQUE INDEX doc_sha_uq ON document (household_id, sha256) WHERE deleted_at IS NULL"
    )
    op.execute(
        "CREATE INDEX doc_list_idx ON document (household_id, member_id, doc_date DESC) "
        "WHERE deleted_at IS NULL"
    )

    op.create_table(
        "document_page",
        sa.Column(
            "document_id",
            sa.String(64),
            sa.ForeignKey("document.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("page_no", sa.Integer, primary_key=True),
        sa.Column("width_pt", sa.Float, nullable=False),
        sa.Column("height_pt", sa.Float, nullable=False),
        sa.Column("route", sa.String(8), nullable=False, server_default="text"),
        sa.Column("text", sa.Text),
    )

    op.create_table(
        "block",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "document_id",
            sa.String(64),
            sa.ForeignKey("document.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("page_no", sa.Integer, nullable=False),
        sa.Column("block_type", sa.String(16), nullable=False, server_default="paragraph"),
        sa.Column("bbox", postgresql.ARRAY(sa.Float), nullable=False),
        sa.Column("text", sa.Text),
        sa.Column("table_data", postgresql.JSONB),
        sa.Column("conf", sa.Float, nullable=False, server_default="0.99"),
        sa.Column("reading_order", sa.Integer, nullable=False, server_default="0"),
    )
    op.execute("CREATE INDEX block_doc_page ON block (document_id, page_no, reading_order)")

    op.create_table(
        "chunk_parent",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("household_id", sa.String(64), nullable=False),
        sa.Column("member_id", sa.String(64), nullable=False),
        sa.Column(
            "document_id",
            sa.String(64),
            sa.ForeignKey("document.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("page_from", sa.Integer),
        sa.Column("page_to", sa.Integer),
        sa.Column("heading_path", postgresql.ARRAY(sa.Text), nullable=False, server_default="{}"),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("token_count", sa.Integer),
        sa.Column("is_current", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("superseded_at", sa.DateTime(timezone=True)),
    )

    op.create_table(
        "chunk",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "parent_id",
            sa.String(64),
            sa.ForeignKey("chunk_parent.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("household_id", sa.String(64), nullable=False),
        sa.Column("member_id", sa.String(64), nullable=False),
        sa.Column(
            "document_id",
            sa.String(64),
            sa.ForeignKey("document.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("document_version", sa.Integer, nullable=False, server_default="1"),
        sa.Column("doc_type", sa.String(32), nullable=False),
        sa.Column("doc_date", sa.Date),
        sa.Column("org", sa.String(200)),
        sa.Column("page_no", sa.Integer, nullable=False),
        sa.Column("bbox", postgresql.ARRAY(sa.Float)),
        sa.Column("char_start", sa.Integer),
        sa.Column("char_end", sa.Integer),
        sa.Column("heading_path", postgresql.ARRAY(sa.Text), nullable=False, server_default="{}"),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("dense", Vector(1024)),
        sa.Column("chunk_version", sa.Integer, nullable=False, server_default="1"),
        sa.Column("is_current", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("superseded_at", sa.DateTime(timezone=True)),
        sa.Column("model_rev", sa.String(64), nullable=False, server_default="none"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.execute(
        "CREATE INDEX chunk_scope_idx ON chunk (household_id, member_id, is_current, doc_date DESC)"
    )
    op.execute("CREATE INDEX chunk_doc_idx ON chunk (document_id, is_current)")
    op.execute("CREATE INDEX chunk_trgm_idx ON chunk USING gin (text gin_trgm_ops)")

    op.create_table(
        "analyte",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("code", sa.String(64), nullable=False, unique=True),
        sa.Column("name_cn", sa.String(80), nullable=False),
        sa.Column("aliases", postgresql.ARRAY(sa.Text), nullable=False, server_default="{}"),
        sa.Column("default_unit", sa.String(32)),
        sa.Column("ref_low", sa.Float),
        sa.Column("ref_high", sa.Float),
        sa.Column("category", sa.String(32)),
    )

    op.create_table(
        "lab_result",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("household_id", sa.String(64), nullable=False),
        sa.Column("member_id", sa.String(64), nullable=False),
        sa.Column(
            "document_id",
            sa.String(64),
            sa.ForeignKey("document.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("page_no", sa.Integer, nullable=False),
        sa.Column("bbox", postgresql.ARRAY(sa.Float)),
        sa.Column("analyte_id", sa.String(64), sa.ForeignKey("analyte.id")),
        sa.Column("analyte_name", sa.String(80), nullable=False),
        sa.Column("value_text", sa.String(64), nullable=False),
        sa.Column("value_num", sa.Float),
        sa.Column("unit", sa.String(32)),
        sa.Column("ref_low", sa.Float),
        sa.Column("ref_high", sa.Float),
        sa.Column("flag", sa.String(8), nullable=False, server_default="unknown"),
        sa.Column("measured_at", sa.Date),
        sa.Column("confidence", sa.Float, nullable=False, server_default="0.5"),
        sa.Column("review_status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("source_text", sa.Text, nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.execute(
        "CREATE INDEX lr_member_analyte ON lab_result (household_id, member_id, analyte_id, document_id)"
    )
    op.execute("CREATE INDEX lr_doc ON lab_result (document_id)")

    analyte_table = sa.table(
        "analyte",
        sa.column("id", sa.String),
        sa.column("code", sa.String),
        sa.column("name_cn", sa.String),
        sa.column("aliases", postgresql.ARRAY(sa.Text)),
        sa.column("default_unit", sa.String),
        sa.column("ref_low", sa.Float),
        sa.column("ref_high", sa.Float),
        sa.column("category", sa.String),
    )
    op.bulk_insert(
        analyte_table,
        [
            {
                "id": _ids("ana", code),
                "code": code,
                "name_cn": name,
                "aliases": aliases,
                "default_unit": unit,
                "ref_low": low,
                "ref_high": high,
                "category": category,
            }
            for code, name, aliases, unit, low, high, category in ANALYTES
        ],
    )


def downgrade() -> None:
    op.drop_table("lab_result")
    op.drop_table("analyte")
    op.drop_table("chunk")
    op.drop_table("chunk_parent")
    op.drop_table("block")
    op.drop_table("document_page")
    op.drop_index("doc_list_idx", table_name="document")
    op.drop_index("doc_sha_uq", table_name="document")
    op.drop_table("document")
