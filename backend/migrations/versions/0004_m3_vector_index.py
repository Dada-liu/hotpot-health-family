"""M3: HNSW index on chunk.dense for vector retrieval.

Revision ID: 0004_m3_vector_index
Revises: 0003_m2_reminders
Create Date: 2026-12-01

参数口径（docs/06 第 2.4 节）：m=16 / ef_construction=64 为 pgvector 常用默认；
查询侧 ef_search=80 由 retrieve/search.py 在会话内 SET LOCAL，
iterative_scan 暂不开启——单家庭 chunk 量在千级，过滤感知扫描的收益测不出来。
dense 为 NULL 的历史行（model_rev="none"）不进索引，重跑 embed 后即可检索。
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0004_m3_vector_index"
down_revision: str | Sequence[str] | None = "0003_m2_reminders"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "CREATE INDEX chunk_dense_hnsw_idx ON chunk "
        "USING hnsw (dense vector_cosine_ops) WITH (m = 16, ef_construction = 64)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS chunk_dense_hnsw_idx")
