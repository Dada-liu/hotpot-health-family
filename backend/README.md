# backend/

M1 已实现：认证（初始化 / 登录 / 登出 / 会话）、成员 CRUD、文档导入（PDF 文本层解析 + 指标抽取 + 分块）、字面检索与问答（结构化数值 / 原文引用 / 五类拒答）、健康检查、两版迁移。

```
backend/
├── app/
│   ├── api/        HTTP 路由（auth、members、documents、qa、health）
│   ├── core/       配置、日志、错误、安全、中间件、ID
│   ├── ingest/     PDF 解析、指标词典与行识别、分块、导入流水线
│   ├── retrieve/   字面召回（pg_trgm）与指标行查询
│   ├── qa/         风险守卫、答案编排（模板抽取）
│   ├── store/      ORM 模型（M0 三张 + M1 七张）
│   └── main.py     create_app()
├── eval/           M1 评测子集（20 条 JSON）
├── migrations/     Alembic（0001_m0_init → 0002_m1_ingest）
├── tests/          unit / integration（含评测用例）
└── pyproject.toml
```

M2 待建：`app/schedule`（提醒）、`app/worker`（后台任务）、`models/embed|rerank|ocr`（模型服务客户端）。在它们出现之前不要提前建空目录。

## 命令

```bash
make db-up && make migrate     # 起库并建表
make dev                       # :8000，/api/docs
make test                      # 无数据库时集成测试自动跳过（M1 共 55 条）
make lint typecheck
```

## M1 的关键取舍

- **同步导入**：`POST /api/documents` 当场解析完再返回，没有 job 队列；代价是大文件请求变慢，好处是前端无需轮询。
- **无模型兜底**：本机没有 bge-m3 / reranker / OCR / LLM，所以检索用 `pg_trgm` 字面召回，答案是模板抽取，`Answer.degraded` 恒为 true。表结构已按 `docs/06` 留好 `dense` 列，后续只换实现。
- **页图渲染**：原文查看走 `GET /api/documents/{id}/pages/{n}.png`（pymupdf 渲染 + 缓存），前端只叠 bbox，不解析 PDF。
- **扫描件不硬撑**：没有文本层就标 `needs_review` + `need_ocr`，不产出空指标。

依赖方向：`api -> ingest / retrieve / qa / core / store`，`store` 不 import service，`core` 不 import api。契约见 `docs/03`、`docs/05`、`docs/06`。
