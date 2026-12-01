# backend/app/store/

数据层。

- `models.py`：SQLAlchemy 2.0 声明式模型。M0 只有 `household` / `app_user` / `member`，字段与 `docs/06` 第 2 节一致。
- `../migrations/`：Alembic 迁移，`0001_m0_init` 对应 M0 三张表。迁移从 `app.core.config` 取连接串，不写死在 ini。

约定：JSONB 用 `JSONB().with_variant(JSON(), "sqlite")`，为将来轻量测试留路；软删除字段 `deleted_at` 不参与唯一约束以外的查询。
