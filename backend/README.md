# backend/

M2 已实现：在 M1（认证、成员、文档导入、字面检索与带引用问答）之上，补了提醒闭环（RRULE 展开 + 懒 sweep + 站内投递 + 完成/顺延/跳过）、成员健康概览（最新指标 / 趋势序列 / 文档时间线）、多轮会话与指代（`conversation/message`），迁移到第 3 版，评测扩到 50 条。

```
backend/
├── app/
│   ├── api/        HTTP 路由（auth、members、documents、qa、reminders、health）
│   ├── core/       配置、日志、错误、安全、中间件、ID
│   ├── ingest/     PDF 解析、指标词典与行识别、分块、导入流水线
│   ├── retrieve/   字面召回（pg_trgm）、指标行查询、成员概览聚合
│   ├── qa/         风险守卫、答案编排（模板抽取）、多轮指代
│   ├── schedule/   提醒规则校验、RRULE 展开、站内 sweep
│   ├── store/      ORM 模型（M0 三张 + M1 七张 + M2 五张）
│   └── main.py     create_app()
├── eval/           评测集（M1 20 + M2 30，共 50 条）
├── migrations/     Alembic（0001_m0_init → 0002_m1_ingest → 0003_m2_reminders）
├── tests/          unit / integration（含评测用例）
└── pyproject.toml
```

M3 待建：`app/worker`（后台任务 / Web Push）、`models/embed|rerank|ocr`（模型服务客户端）。在它们出现之前不要提前建空目录。提醒的展开与投递已经在 `app/schedule`，由读写接口触发，没有常驻进程。

## 命令

```bash
make db-up && make migrate     # 起库并建表
make dev                       # :8000，/api/docs
make test                      # 无数据库时集成测试自动跳过（M2 共 95 条）
make lint typecheck
```

## M2 的关键取舍

- **没有 worker 的提醒**：`sweep` 挂在 `GET /notifications`、`GET/PATCH /reminders` 上，展开 60 天窗口并把到期项认领为 `sent`。好处是不用维护常驻进程；代价是没人访问就不会准时投递，且顺延没有次数上限。
- **概览不是新的数据源**：`/members/{id}/overview` 只是把 `lab_result` 和 `document` 聚合，不建物化视图；趋势只画有 ≥2 个数值的指标。
- **多轮是规则不是模型**：`dialog.resolve()` 只在问题没有指标名、且含指代词时，回看最近 6 条用户消息改写；不理解修饰语，也不跨两轮推理。

## M1 的关键取舍

- **同步导入**：`POST /api/documents` 当场解析完再返回，没有 job 队列；代价是大文件请求变慢，好处是前端无需轮询。
- **无模型兜底**：本机没有 bge-m3 / reranker / OCR / LLM，所以检索用 `pg_trgm` 字面召回，答案是模板抽取，`Answer.degraded` 恒为 true。表结构已按 `docs/06` 留好 `dense` 列，后续只换实现。
- **页图渲染**：原文查看走 `GET /api/documents/{id}/pages/{n}.png`（pymupdf 渲染 + 缓存），前端只叠 bbox，不解析 PDF。
- **扫描件不硬撑**：没有文本层就标 `needs_review` + `need_ocr`，不产出空指标。

依赖方向：`api -> ingest / retrieve / qa / core / store`，`store` 不 import service，`core` 不 import api。契约见 `docs/03`、`docs/05`、`docs/06`。
