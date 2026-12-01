# backend/

M0 已实现的部分：认证（初始化 / 登录 / 登出 / 会话）、成员档案 CRUD、健康检查、第一个数据库迁移。

```
backend/
├── app/
│   ├── api/        HTTP 路由（auth、members、health）
│   ├── core/       配置、日志、错误、安全、中间件、ID
│   ├── store/      ORM 模型（M0 仅 household / app_user / member）
│   └── main.py     create_app()
├── migrations/     Alembic（0001_m0_init）
├── tests/          unit / integration
├── alembic.ini
└── pyproject.toml
```

M1 待建：`app/ingest`（解析流水线）、`app/retrieve`（混合检索）、`app/qa`（LangGraph）、`app/schedule`（提醒）、`app/worker`（进程入口）。在它们出现之前不要提前建空目录。

## 命令

```bash
make db-up && make migrate     # 起库并建表
make dev                       # :8000，/api/docs
make test                      # 无数据库时集成测试自动跳过
make lint typecheck
```

依赖方向：`api -> core / store`，`store` 不 import service，`core` 不 import api。契约见 `docs/03`、`docs/06`。
