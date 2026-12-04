# 技术架构

状态：v0.1

需求依据：[01-requirements.md](01-requirements.md)

调研依据：[02-community-research.md](02-community-research.md)

相关：[04-document-pipeline.md](04-document-pipeline.md)、[05-retrieval-and-qa.md](05-retrieval-and-qa.md)、[06-data-model-and-api.md](06-data-model-and-api.md)、[09-security-privacy.md](09-security-privacy.md)、[10-implementation.md](10-implementation.md)

## 1. 设计原则



1. **证据优先于流畅**。系统可以回答得笨拙，但不能回答得没有出处。引用、置信度、待确认都是产品的一等公民。

2. **一个数据库**。向量、全文、任务、检查点、业务表全在 PostgreSQL。少一个组件就少一处备份、一处权限、一处故障。

3. **结构化优先于切块**。能用一行结构化数据回答的问题，不进向量检索。

4. **错误要可见**。解析错误进待确认队列，检索不足进降级回答，引用不实被丢弃并记录。禁止静默兜底。

5. **本地优先、可离线**。除用户显式开启的模型服务外，全链路可在断网机器上跑通。

6. **契约先于代码**。表结构、接口、状态机、阈值写进 `docs/` 再实现；实现与文档冲突时以文档为准。

## 2. 关键设计决策（ADR）

### ADR-01 单家庭、本地部署，而不是多租户 SaaS

**问题**：医疗健康属于敏感个人信息，一旦上云集中存储，合规义务（单独同意、影响评估、跨境、等保）与泄露后果都会指数级上升。

**方案**：v1 单家庭、单机、默认只监听 `127.0.0.1`；数据目录可整包导出与迁移；不做账号体系之外的机构能力。

**代价**：无法做 "分享给亲戚" 的轻量协作（M3 用只读令牌补）、无法集中运维。换来的是合规面最小、演示与自部署成本最低。

### ADR-02 只用 PostgreSQL，不引入 Redis / 消息队列 / 独立向量库

**问题**：需要向量检索、中文全文检索、异步任务、LangGraph 检查点、业务事务。常规做法是 PG + Redis + Qdrant/Milvus + Celery。

**方案**：全部落 PG：



| 需求    | 实现                                                   |
| ----- | ---------------------------------------------------- |
| 向量    | `pgvector 0.8`，`vector(1024)` + HNSW；稀疏用 `sparsevec` |
| 关键词   | `tsvector` + `pg_jieba`（`jiebacfg`）                  |
| 异步任务  | `job` 表 + `FOR UPDATE SKIP LOCKED` 认领                |
| 会话检查点 | LangGraph `PostgresSaver`                            |
| 提醒调度  | `reminder` / `occurrence` / `delivery` 表             |

**代价**：任务吞吐受 PG 限制（单家庭场景下毫无压力：导入并发 ≤ 3，问答并发 ≤ 5）；监控指标要自己写。收益是备份只需 `pg_dump` + 附件目录，部署只需一个 compose 文件。

**失效条件**：单机 QPS > 50 或 chunk > 500 万时重评。届时先加只读副本，再加独立向量库。

### ADR-03 双轨索引：结构化记录 + 文本 chunk

**问题**：只做 chunk 检索，回答不好 "肌酐三年趋势"" 今年自付多少 "这类聚合问题；只做结构化，又读不懂" 超声提示肝内回声增强，建议复查 " 这种叙述。

**方案**：



* **结构化轨**：`lab_result`（指标行）、`clinical_event`（就诊事件）、`medication`（用药）、`cost_item`（费用）、`invoice`（发票）。回答聚合类问题走 SQL。

* **文本轨**：`chunk`（child）+ `chunk_parent`，承载报告叙述、结论、医生意见、影像描述。

* 两轨通过 `document_id` / `block_id` 互相指回同一处原文。

**代价**：抽取环节变重，需要词典与人工确认；好处是事实类问题的准确率与可解释性远高于向量检索。

### ADR-04 查询分流：三类问题三条路

**问题**：一个 "路由" 走天下会把聚合问题塞进向量检索，把越界问题塞进生成模型。

**方案**：入口先分类，再进不同子图：



| 类型             | 判定信号                                       | 路径             |
| -------------- | ------------------------------------------ | -------------- |
| `structured`   | 含指标名 + 时间 / 比较 / 汇总词（"多少"" 变化 ""总计"" 哪年 "） | SQL 查询 + 轻量生成  |
| `narrative`    | 问叙述、结论、医嘱、影像描述                             | 混合检索 → 重排 → 生成 |
| `refuse`       | 诊断、剂量、急症、他人数据、法律保险                         | 固定话术，直接返回      |
| `out_of_scope` | 与档案无关                                      | 说明能力边界         |

模糊时默认 `narrative`（宁可多检索，不可错拒），但分类结果记入 trace，供评测调优。

### ADR-05 解析器可插拔 + 结果待确认

**问题**：体检报告 / 化验单的表格解析不可能 100% 正确；换医院、换模板就退化。

**方案**：`Parser` 接口统一输出 `blocks`（含类型、bbox、表格单元格、置信度）；v1 两个实现（文本层直抽、PaddleOCR-VL）；结构化抽取再基于 blocks 做，产出带置信度的字段；低于阈值进待确认队列。

**代价**：多一层人工操作。但把 "错得看不见" 换成 "错得看得见"，这是医疗数据的底线。

### ADR-06 引用由服务端校验，模型只给句柄

**问题**：让模型自由写 "来源：体检报告.pdf" 会产出真实文件 + 错误结论，比没有引用更危险。

**方案**：上下文打包时给每个证据块分配句柄 `S1..Sn`；模型输出结构化引用数组（句柄 + 支撑片段）；服务端校验句柄属于本轮候选、片段能在原文中定位；不通过则丢弃该引用并触发重写或降级。

**代价**：多一次校验与可能的二次生成；收益是 "点开一定对得上"。

### ADR-07 提醒的事实源是数据库，不是定时器

**问题**：进程内 `APScheduler` 重启即丢，多实例重复投递；Celery 需要 broker，单机场景过重。

**方案**：`reminder` 存 RRULE（含 TZID），物化未来 60 天 `occurrence`；worker 每 30s 轮询认领到期项，`(reminder_id, occurrence_at)` 唯一约束保证幂等；投递记录单独落 `delivery` 表。

**代价**：最多 30s 的触发延迟（提醒场景完全够用）；需要自己写补跑与重试。详见 [07-scheduling.md](07-scheduling.md)。

### ADR-08 API 与 worker 同镜像、双进程

**问题**：解析、嵌入、OCR 都是长任务，不能占请求线程；但又不想引入队列中间件。

**方案**：同一代码镜像，两种启动命令：`api`（FastAPI + SSE）与 `worker`（任务轮询 + 提醒调度）。worker 可水平扩到 2 个实例（`SKIP LOCKED` 保证不重复）。

**代价**：进程间只能通过数据库通信，任务结果必须落库；好处是部署简单、状态可恢复。

### ADR-09 前端 Vue 3 SPA + SSE，不做 SSR

**问题**：文档查看器、引用高亮、趋势图都重交互；SSR 对首屏有一点好处，但会引入一套 Node 运行时。

**方案**：Vue 3 + Vite + Pinia + TypeScript；问答流式用 SSE（`text/event-stream`）；PDF 用 `pdf.js` 渲染，高亮层用 bbox 绝对定位叠在 canvas 上。

**代价**：首屏依赖 JS 加载（本地部署可忽略）；SEO 无关。

### ADR-10 模型服务独立进程，API 不加载权重

**问题**：bge-m3 与 reranker 各约 2.3GB 权重，加载进 API 进程会让内存、启动时间、并发全部变差，也无法独立扩缩。

**方案**：独立 `models` 服务（FastAPI + FlagEmbedding，或 TEI）：



| 服务       | 接口                                                        | 说明                  |
| -------- | --------------------------------------------------------- | ------------------- |
| `embed`  | `POST /embed` → `{dense[1024], sparse{token_id: weight}}` | 批量 ≤ 32；FP16；GPU 可选 |
| `rerank` | `POST /rerank` → `[{index, score}]`                       | 一次 ≤ 50 对；超时 3s     |
| `ocr`    | `POST /parse` → `blocks[]`                                | PaddleOCR-VL；可单独扩   |

**代价**：多一个进程与一次网络跳转（本机回环，< 5ms）；好处是模型可换、可降级、可单独重启。

## 3. 系统上下文



```
┌────────────────────────────┐
│ 浏览器（Vue 3 SPA）         │
│ 档案 / 查看器 / 问答 / 提醒  │
└──────┬──────────────┬──────┘
       │ REST + SSE   │ 静态资源
       │              │
┌──────▼──────────────▼──────────────────────────────────────────┐
│ api（FastAPI）                                                  │
│  ├ auth / household / member                                    │
│  ├ documents（上传、列表、原文、待确认）                          │
│  ├ qa（LangGraph 入口，SSE 流式）                                │
│  └ reminders                                                    │
└──────┬──────────────────────────────────────────────────────────┘
       │ SQL（同一 PG）
┌──────▼──────────────────────────────────────────────────────────┐
│ PostgreSQL 16                                                    │
│  pgvector 0.8 · pg_jieba · 业务表 · job · occurrence · checkpoint │
│  附件不在库里：文件落 data/files，库里只存元数据与路径             │
└──────▲──────────────────────────────────────────────────────────┘
       │ SQL
┌──────┴──────────────────────────────────────────────────────────┐
│ worker                                                           │
│  ├ ingest：classify → parse → structure → chunk → embed → index   │
│  └ scheduler：occurrence 认领 → delivery                          │
└──────┬──────────────────────────────────────────────────────────┘
       │ HTTP（回环）
┌──────▼────────────┬──────────────┬──────────────┬───────────────┐
│ embed（bge-m3）    │ rerank       │ ocr          │ llm（可选）    │
│ dense + sparse     │ v2-m3        │ PaddleOCR-VL │ 本地或云端     │
└───────────────────┴──────────────┴──────────────┴───────────────┘
```

外部依赖只有两个，且都可关闭：LLM（无则降级为抽取式回答）、云 OCR（默认关闭）。

## 4. 模块划分



| 模块         | 职责                           | 依赖                     | 明确不做                        |
| ---------- | ---------------------------- | ---------------------- | --------------------------- |
| `api`      | HTTP 契约、鉴权、参数校验、SSE、事务边界     | services / store       | 不写业务算法、不加载模型                |
| `ingest`   | 分类、解析、结构化、分块、嵌入、入库           | store、models 客户端       | 不处理 HTTP、不决定权限              |
| `retrieve` | 查询构造、混合检索、RRF、重排、父块展开        | store、models 客户端       | 不生成自然语言                     |
| `qa`       | LangGraph 图、意图路由、提示词、引用校验、拒答 | retrieve、llm 客户端、store | 不直接写 SQL 之外的检索逻辑            |
| `settings` | 家庭级配置合并、校验、连通性检查、重建索引      | store、models 客户端       | 不处理 HTTP、不写业务数据             |
| `schedule` | RRULE 展开、occurrence 物化、认领、投递 | store、notify           | 不负责生成提醒内容（由 qa/ingest 产出建议） |
| `store`    | ORM 模型、仓储函数、迁移               | 无（仅 SQLAlchemy）        | 不含业务判断                      |
| `web`      | 页面、组件、状态、SSE 消费              | api types              | 不做权限判断（以服务端为准）              |
| `eval`     | 评测集、运行器、报告、基线                | retrieve、qa            | 不参与线上请求                     |

依赖方向（单向，禁止反向）：



```
web ──> api types
api ──> qa ──> retrieve ──> store
api ──> ingest ──> store
api ──> schedule ──> store
api / qa ──> settings ──> store
worker ──> ingest / schedule
eval ──> qa / retrieve
```

## 5. 关键链路

### 5.1 上传与入库



```
POST /documents (multipart)
  → 存文件（sha256 命名）→ 建 document(status=uploaded) → 建 job(type=ingest)
  → 202 {document_id, job_id}

worker:
  claim job (SKIP LOCKED)
  → classify：类型 / 成员 / 机构 / 日期（规则 + LLM，低置信转人工）
  → parse：文本层或 OCR → blocks（page, bbox, type, cells）
  → structure：lab_result / medication / cost / event（带 confidence）
  → chunk：child + parent，写位置与标题路径
  → embed：dense + sparse（批量）
  → index：写 chunk 行（含向量）→ document(status=indexed)
  → 若有 low/medium 置信字段 → status=needs_review，进待确认队列
```

任一步失败：`job.attempt += 1`，指数退避重试 ≤ 3 次，仍失败则 `document(status=failed, reason=...)`，界面可 "重试" 或 "换解析器重跑"。所有步骤按 `(document_id, stage, parser_version)` 幂等。

M6 实装：`job` 表与 worker 已上线。上传先建文档与 job：`FHK_JOB_MODE=worker` 返回 202 + `job_id`，worker 用 `FOR UPDATE SKIP LOCKED` 认领并执行；`inline` 模式在请求内跑完（本地默认）。失败按 2^n 秒退避重试 3 次，仍失败则文档 `failed`。阶段仍是 `uploaded → parsed → indexed`，没有六阶段拆分。

### 5.2 提问



```
POST /qa/ask {conversation_id, member_id|all, question}
  → 落 user message → 启动 LangGraph（thread_id = conversation_id）
  → SSE：
      event: route      {type: structured|narrative|refuse|out_of_scope}
      event: evidence   {handles: [{S1, doc, page, snippet}]}   // 先给证据，再给答案
      event: token      {text}
      event: reset      {text}                                  // 校验改动了已下发正文：整体覆盖
      event: citation   {handle, doc_id, page_no, bbox}
      event: done       {message_id, latency_ms, first_token_ms, degraded?}
```

先发 `evidence` 再发 `token` 是刻意的：用户能在生成过程中就点开原文核对。`reset` 只在"已经发给前端的正文被校验改掉"时出现（越界句柄、引用被丢弃、降级到模板摘录），前端拿它整体替换，不做增量处理。

M6 实装：问答编排已改为 LangGraph 状态图（guard → route → retrieve → generate → finish）；`POST /qa/ask/stream` 按 route/evidence/token/citation/warning/done 下发 SSE，前端流式渲染。

M7 实装：生成改成真流式。`OllamaClient.chat_stream` 走 `stream=true`（仍是 `format=json`），`qa/stream.py` 从 JSON 里增量解码 `answer_md` 字符串值（处理 `\n`、`\uXXXX`、跨分片转义），每解出一段立即下发；句柄 `[Sx]` 边解边校验，越界立即中止并降级。流结束后仍走完整 L1+L2 校验，正文被改动就下发 `reset`。`done` 增加 `first_token_ms`。`make perf` 用假模型断言 P95（首字 ≤ 2.5s、端到端 ≤ 8s）。

### 5.3 提醒



```
创建规则 → 展开未来 60 天 occurrence（幂等 upsert）
worker 每 30s：
  SELECT ... FROM occurrence
   WHERE status='pending' AND due_at <= now()
   ORDER BY due_at LIMIT 50
   FOR UPDATE SKIP LOCKED
  → 写 delivery（唯一键 reminder_id+occurrence_at）
  → 推送站内/浏览器 → 标 sent
```

M6 实装：`reminder/occurrence/delivery` 三张表 + worker 常驻巡检（每 30s 对全部家庭 sweep）。读写接口仍保留一次 sweep 作为兜底，避免 worker 停止时完全失效。详见 [07-scheduling.md](07-scheduling.md) 第 12 节。

## 6. 部署形态



| 服务       | 镜像 / 实现                                 | 端口      | 资源（最低）            | 必需     |
| -------- | --------------------------------------- | ------- | ----------------- | ------ |
| `db`     | `pgvector/pgvector:pg16` + pg\_jieba 编译 | 5432    | 2C4G，20GB 盘       | 是      |
| `api`    | 本项目                                     | 8000    | 1C1G              | 是      |
| `worker` | 本项目（同镜像）                                | —       | 1C2G              | 是      |
| `web`    | nginx 托管 `web/dist`                     | 5173/80 | 0.2C256M          | 是      |
| `embed`  | FlagEmbedding 服务                        | 8081    | 2C4G（CPU）/ GPU 8G | 是      |
| `rerank` | FlagEmbedding 服务                        | 8082    | 2C4G / GPU 8G     | 是      |
| `ocr`    | PaddleOCR-VL                            | 8083    | 4C8G / GPU 8G     | 扫描件才需要 |
| `llm`    | Ollama /vLLM/ 外部 API                    | 11434   | 视模型               | 否（可降级） |

存储布局：



```
data/
  files/<sha256 前两位>/<sha256>.pdf      # 原件，只读
  derived/<document_id>/page-001.png      # 渲染缓存（可重建）
  backups/                                # pg_dump + files 归档
```

M6 实装：`docker-compose.yml` 有 `db`、`api`、`worker`、`web` 四个服务；`api` 与 `worker` 同镜像不同命令。`embed` 与 `llm` 仍是宿主机 Ollama（11434）；`rerank` 是宿主机独立进程（8082）；`ocr` 在 API 进程内加载。

## 7. 容量与性能预算

规模假设（NFR-04）：10 成员、5,000 文档、200,000 chunk、20GB 附件。



| 操作         | 目标     | 预算分配                                                     |
| ---------- | ------ | -------------------------------------------------------- |
| 单问 P95     | 8s     | 路由 0.3s + 检索 0.4s + 重排 0.5s + 生成 6s + 校验 0.3s            |
| 首字         | 2.5s   | 路由 + 检索 + 首 token                                        |
| 混合检索 P95   | 1.2s   | dense 0.2s + sparse 0.3s + 全文 0.1s + RRF 0.05s + 重排 0.5s |
| 10 页文本 PDF | 60s    | 抽取 5s + 结构化 10s + 分块 2s + 嵌入 30s + 入库 5s                 |
| 10 页扫描 PDF | 180s   | OCR 120s + 其余 60s                                        |
| 提醒轮询       | 30s 一次 | 单次查询 < 20ms（`(status, due_at)` 索引）                       |

## 8. 失败模式与降级



| 故障        | 检测               | 行为                                | 用户看到                 |
| --------- | ---------------- | --------------------------------- | -------------------- |
| 嵌入服务不可用   | 连接失败 / 超时 5s     | job 退避重试 3 次；期间文档停在 `structured`  | "正在建立索引，稍后自动继续"      |
| OCR 服务不可用 | 同上               | 扫描件失败可换解析器重跑；文本层 PDF 不受影响         | "扫描件解析失败，可重试或改用图片导入" |
| LLM 不可用   | 超时 20s / 5xx     | 降级为抽取式回答：返回检索到的原文片段 + 引用          | "模型暂不可用，以下是档案原文"     |
| 重排不可用     | 超时 3s            | 跳过重排，用 RRF 原序，标记 `degraded=true`  | 答案照常，质量下降（记录在 trace） |
| 检索结果不足    | top 分数 < 阈值      | 不放宽到全库乱查；回答 "档案里没有相关记录"           | 明确的 "没找到" + 建议补充材料   |
| 引用校验失败    | 句柄不存在 / 片段定位失败   | 丢弃该引用；全部失败则重写一次，仍失败则回退为原文摘录       | 无引用的结论不展示            |
| 数据库不可用    | 连接池失败            | API 返回 503 + 重试提示；SSE 发送 error 事件 | "服务暂时不可用"            |
| 提醒重复投递    | `delivery` 唯一键冲突 | 忽略第二次                             | 只收到一条                |

原则：**宁可少答，不可错答；宁可明说降级，不可假装正常**。

M5 实装：模型故障的降级矩阵落在 [05-retrieval-and-qa.md](05-retrieval-and-qa.md) 第 12 节，已覆盖 embed/rerank/LLM/OCR 四类；`job` 退避重试与 SSE `error` 事件因无队列、无 SSE 不适用。数据库不可用时 API 仍返回 500 而非 503，未单独映射。

## 9. 可观测性



* 结构化日志（JSON）：`ts, level, module, request_id, trace_id, document_id, job_id, stage, duration_ms, error_code`。不含正文、答案、抽取值。

* `ingest_run` 表：每次处理记录阶段耗时、解析器版本、置信度分布，用于评估解析质量。

* `qa_trace` 表：每次问答记录路由结果、候选 chunk id 与分数、重排后顺序、生成耗时、引用校验结果、是否降级。**存 id 与分数，不存正文**。

* 指标（`/metrics`，Prometheus 文本格式）：队列深度、各阶段 P50/P95、失败率、检索命中率、拒答率。

* 可选接入 LangSmith/Langfuse 做节点级追踪，默认关闭（会外发数据）。

M5 实装：只有第一条（JSON 结构化日志）落地；`ingest_run`、`qa_trace`、`/metrics` 均未建。问答的可观测性目前只有 `audit_log` 的 `qa.ask`（记 intent/risk/降级与否，不记候选与分数）。没有候选分数就无法复盘"为什么没召回"，这是 v1 的已知盲区。

## 10. 与安全文档的边界

本文只描述 "结构上怎么隔离"。权限模型、加密、审计、PIPL 对应动作见 [09-security-privacy.md](09-security-privacy.md)；实现顺序与测试策略见 [10-implementation.md](10-implementation.md)。

## 11. 实装差异与决策（M0–M5）

处理口径，三选一，逐条落表，不允许"代码改了、文档不写"：

- **代码已实现**：这次直接改了代码，让实现符合原来的约定。
- **文档已修改（和代码对齐）**：这次改的是文档，把约定改成现在的实现。
- **文档保持不变（待修改代码）**：约定先留着，代码还没做；缺什么、为什么、什么时候补，都写在这里。

| # | 契约条目 | 契约要求 | 实装 | 怎么处理 |
| --- | --- | --- | --- | --- |
| A1 | ADR-02 异步任务 | `job` 表 + `FOR UPDATE SKIP LOCKED` 认领 | `job` 表 + `app/jobs` 队列；worker 用 SKIP LOCKED 认领，失败指数退避重试 3 次 | 代码已实现（迁移 0009） |
| A2 | ADR-02 中文全文 | `tsvector` + `pg_jieba` | `pg_trgm` + `ILIKE` / `similarity()` | 文档已修改（和代码对齐）。官方 pgvector 镜像无 jieba，换镜像成本高于收益；见 06 §2.4 |
| A3 | ADR-02 稀疏向量 | `sparsevec(250002)` 第三路召回 | 无稀疏列；dense + lexical 两路 RRF | 文档已修改（和代码对齐）。`qwen3-embedding` 不出稀疏向量；见 05 §10.3 |
| A4 | ADR-03 双轨结构化 | `lab_result/clinical_event/medication/cost_item/invoice` | 只建 `lab_result` | 文档已修改（和代码对齐）（v1 只做体检/化验指标）。其余四表与抽取列还没做，触发条件：费用或用药类问题进评测集 |
| A5 | ADR-04 四分类 | 轻量模型分类 + 槽位抽取，含 `out_of_scope` | 规则守卫（`qa/guard.py`）+ 指标词典命中走 SQL，否则混合检索；无槽位、无 `out_of_scope` | 文档已修改（和代码对齐）。风险：与档案无关的问题落到"没找到"而不是能力边界说明 |
| A6 | ADR-05 解析器可插拔 | `Parser` 接口 + `pdf_text`/`paddleocr_vl`/`textin` | `pdf_text` + `rapidocr`，无抽象接口，换引擎要改 `ingest/pipeline.py` | 文档已修改（和代码对齐）。第三个解析器出现前不抽接口（AGENTS：第二个调用者才抽象） |
| A7 | ADR-06 引用校验 | L1 存在性 + L2 定位 + L3 蕴含 | L1 + L2（`qa/generate.py`） | 文档保持不变（待修改代码）（L3 未做）。代价：引用"能定位"但不保证"能支持该句"；见 05 §7 |
| A8 | ADR-07 提醒事实源 | 常驻 worker 每 30s 认领 occurrence | 三张表已建；sweep 在读写请求内触发 | 文档已修改（和代码对齐）。代价：无人访问不投递；见 07 §12 |
| A9 | ADR-08 双进程 | 同镜像 `api` + `worker` | 同一镜像可跑 `app.jobs.worker`；compose 增加 worker 服务 | 代码已实现。`FHK_JOB_MODE=inline` 时仍可在 API 内同步跑完（本地开发默认） |
| A10 | ADR-09 SSE | `text/event-stream` 五类事件 | `POST /qa/ask/stream` 输出 route/evidence/token/citation/warning/done，另有 reset | 代码已实现。token 由模型分片增量解码得到，不再是生成完再切块 |
| A11 | ADR-10 模型独立 | `embed`/`rerank`/`ocr`/`llm` 四个独立服务 | Ollama 承担 embed+llm；rerank 独立进程；OCR 在 API 进程内 | 文档已修改（和代码对齐）（部分）。embed 与 llm 共进程，模型切换要重启 Ollama |
| A12 | §5.1 上传 | 202 + job + 六阶段状态机 | worker 模式 202 + `job_id`；inline 模式 201；状态仍是 `uploaded→parsed→indexed` | 部分代码已实现：异步与 job 已有，六阶段未拆 |
| A13 | §5.2 提问 | route/evidence/token/citation/done | 按该顺序下发；`done` 带 `first_token_ms`；另有一次性 JSON 兼容端点 | 代码已实现（token 为模型分片增量，正文被校验改动时补 `reset`） |
| A14 | §5.3 提醒 | worker 30s 轮询 | worker 每 30s 对全部家庭 sweep；读写接口仍保留兜底 sweep | 代码已实现 |
| A15 | §6 部署 | 8 个服务 | compose 只有 db/api/web | 文档已修改（和代码对齐）。见 §6 末尾注 |
| A16 | §7 性能预算 | 20 万 chunk、P95 8s 等 | 首字/端到端延迟已有假模型门禁（`make perf`）；20 万 chunk 未压测 | 部分代码已实现（延迟断言）。NFR-04 达标前不对外宣称这些数字 |
| A17 | §9 可观测 | `ingest_run` + `qa_trace` + `/metrics` | `ingest_run`、`qa_trace` 已落库；SSE 问答也写 trace | 部分代码已实现。`/metrics` 仍未做 |
| A18 | 模块表 | 未列 `settings` | 新增 `app/settings`（配置合并、健康检查、重建索引） | 文档已修改（和代码对齐）：补模块行与 `api / qa → settings → store` 依赖 |

v1 实际建表清单与未建表见 [06-data-model-and-api.md](06-data-model-and-api.md) 第 2.8 节。