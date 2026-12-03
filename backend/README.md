# backend/

M3 已实现：在 M2（认证、成员、提醒闭环、健康概览、多轮指代、50 条评测）之上接入本机模型——向量检索（Ollama qwen3-embedding 写 `chunk.dense + model_rev`，dense + 字面 RRF 融合，HNSW 索引迁移 0004）、重排（独立进程 bge-reranker-v2-m3，top 8）、LLM 生成（qwen2.5:14b，证据约束 + `[Sx]` 引用 + 服务端 L1/L2 校验，证据不足裁决 no_answer）、扫描件 OCR（RapidOCR 逐页路由 + 行聚类）。模型客户端集中在 `app/models/`，业务代码不直接调 Ollama。降级矩阵见 docs/05 第 12 节。

```
backend/
├── app/
│   ├── api/        HTTP 路由（auth、members、documents、qa、reminders、health）
│   ├── core/       配置、日志、错误、安全、中间件、ID
│   ├── ingest/     PDF 解析（文本层/OCR 双路由）、指标词典与行识别、分块、嵌入、导入流水线
│   ├── models/     模型客户端（ollama 嵌入/生成、rerank 服务、ocr 引擎），配置全在 core/config.py
│   ├── retrieve/   混合召回（pg_trgm 字面 + dense 向量，RRF 融合）、重排、指标行查询、概览聚合
│   ├── qa/         风险守卫、生成（提示词/引用校验/sufficiency 裁决）、多轮指代、答案编排
│   ├── schedule/   提醒规则校验、RRULE 展开、站内 sweep
│   ├── store/      ORM 模型（M0 三张 + M1 七张 + M2 五张）
│   └── main.py     create_app()
├── eval/           评测集（M1 20 + M2 30 + M3 改写问法对比 12 条）与对比运行器
├── migrations/     Alembic（0001 → 0002 → 0003 → 0004_m3_vector_index）
├── tests/          unit / integration（含评测用例；模型用例在 Ollama/rapidocr 不可用时跳过）
└── pyproject.toml
```

M3 未建：`app/worker`（导入仍是请求内同步，OCR/嵌入耗时在本机可接受）。重排是 `models/rerank/` 下的独立进程，由 `make rerank` 启动，不在本目录。

## 命令

```bash
make db-up && make migrate     # 起库并建表（docker compose db，55432）
make dev                       # :8000，/api/docs
make rerank                    # 重排服务 :8082（可选；不起则问答自动降级并注明）
make test                      # 无数据库时集成测试自动跳过（M3 共 112 条）
make lint typecheck
```

依赖新增（相对 M2）：`httpx`（Ollama 客户端）、`rapidocr` + `onnxruntime`（OCR，合计约 90MB）。重排服务依赖（sentence-transformers / torch / transformers<5）只装在 `models/rerank/requirements.txt`，不进入 API 进程（ADR-10）。

## M3 的关键取舍

- **门控由生成裁决，不由绝对分数**：实测 bge 在单 chunk 语料上命中类 0.002–0.38、不存在类 ≤0.024，任何 `min_rerank_score` 绝对阈值双向都分不开；docs/05 的 grade 语义落进 generate——提示词条款 4 约定证据不足输出空 citations，服务端返回确定性"没找到"。重排只做排序截断。
- **生成失败可降级、可审计**：模型超时/输出非 JSON/引用校验不过（重试 1 次）→ 模板摘录兜底，`degraded=true` + note 说明；坏句柄、无法定位的 quote 绝不放行。
- **嵌入失败只跳过向量**：chunk 留 `dense=NULL, model_rev="none"`，文档仍 `indexed`，字面召回兜底；HNSW 索引不含 NULL 行。
- **OCR 不自动确认**：扫描件指标全部进待确认；OCR 引擎不可用/单页失败按"无文本"处理，整份仍无文本则落 `need_ocr`（与 M1 一致）。

## M2 的关键取舍

- **没有 worker 的提醒**：`sweep` 挂在 `GET /notifications`、`GET/PATCH /reminders` 上，展开 60 天窗口并把到期项认领为 `sent`。好处是不用维护常驻进程；代价是没人访问就不会准时投递，且顺延没有次数上限。
- **概览不是新的数据源**：`/members/{id}/overview` 只是把 `lab_result` 和 `document` 聚合，不建物化视图；趋势只画有 ≥2 个数值的指标。
- **多轮是规则不是模型**：`dialog.resolve()` 只在问题没有指标名、且含指代词时，回看最近 6 条用户消息改写；不理解修饰语，也不跨两轮推理。

## M1 的关键取舍

- **同步导入**：`POST /api/documents` 当场解析完再返回，没有 job 队列；代价是大文件请求变慢（OCR 文档更明显），好处是前端无需轮询。
- **页图渲染**：原文查看走 `GET /api/documents/{id}/pages/{n}.png`（pymupdf 渲染 + 缓存），前端只叠 bbox，不解析 PDF。
- **扫描件不硬撑**：没有文本层且 OCR 也失败就标 `needs_review` + `need_ocr`，不产出空指标。

依赖方向：`api -> ingest / retrieve / qa / core / store / models`，`models` 不 import 业务层，`store` 不 import service，`core` 不 import api。契约见 `docs/03`、`docs/05`、`docs/06`。
