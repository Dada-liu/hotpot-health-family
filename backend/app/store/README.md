# backend/app/store/

数据层。

- `models.py`：SQLAlchemy 2.0 声明式模型。字段与 `docs/06` 对齐；当前实装差异见 `docs/06` 的 M1.1 注记。
- `purge.py`：文档/成员删除时的子表与磁盘文件清理；由 API 在事务内调用。
- `../migrations/`：Alembic 迁移。迁移从 `app.core.config` 取连接串，不写死在 ini。

约定：JSONB 用 `JSONB().with_variant(JSON(), "sqlite")`，为将来轻量测试留路；删除必须同时清理 `chunk`、`lab_result` 与原件文件，不能只隐藏文档行。
