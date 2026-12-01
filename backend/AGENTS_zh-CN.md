# AGENTS.md（中文备份）— backend

FastAPI + 同步 SQLAlchemy 2.x + Alembic + PostgreSQL，Python 3.12+。

# 规则

1. 配置只从 `app/core/config.py` 读，其他位置禁止 `os.getenv`。
2. 路由只做 HTTP 层的事：校验、鉴权、调用、返回；除简单仓储调用外不写 SQL。
3. 所有写接口都过 `CsrfMiddleware`；新增豁免必须先在 `docs/09` 写安全说明。
4. 错误统一 `raise AppError(code, message, status)`，保持 `{"error": {...}}` 响应形状。
5. 日志禁止出现姓名、文档正文、金额、问题原文；只记 id 与计数。
6. 改表结构：先改 `docs/06`，再写迁移，最后改模型；迁移必须可回滚。
7. `Base.metadata.create_all` 只能在测试里用。
8. 新接口必须配 `tests/integration` 用例；有逻辑的再加单元测试。
9. 不要在 API 进程里加载嵌入/重排模型（ADR-10）。

# 完成前

`make lint && make typecheck && make test` 全绿。
