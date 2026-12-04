# 实施计划

状态：v0.1
上游：[03-architecture.md](03-architecture.md)、[06-data-model-and-api.md](06-data-model-and-api.md)
相关：[08-evaluation.md](08-evaluation.md)（门禁）、[09-security-privacy.md](09-security-privacy.md)（上线检查）

## 1. 实施顺序的三个约束

1. **契约先行**：M0 结束时，表结构、API、状态机、评测集骨架全部可评审。之后不再大改 schema。
2. **先闭环再增强**：M1 只追"能导入、能问、能回原文"，不做趋势图、不做导出、不做分享。
3. **每步可验收**：每个里程碑有明确的"退出条件"，不满足不开下一个。

## 2. 目录结构

```
family-health-management/
├── PRD.md                     # 用户输入，只读
├── README.md  AGENTS.md  AGENTS_zh-CN.md
├── Makefile
├── docker-compose.yml
├── .env.example
├── docs/                      # 已存在，见 docs/README.md
├── backend/
│   ├── pyproject.toml
│   ├── app/
│   │   ├── main.py
│   │   ├── api/               # 路由：auth/members/documents/reviews/qa/reminders/settings
│   │   ├── core/              # 配置、日志、安全、依赖注入、异常
│   │   ├── store/             # ORM 模型、仓储、alembic/
│   │   ├── ingest/            # classify / parsers / structure / chunk / index
│   │   ├── retrieve/          # query_build / hybrid / rerank / assemble
│   │   ├── qa/                # graph / nodes / prompts / citations / refusal
│   │   ├── schedule/          # rrule / expand / dispatch / notify
│   │   └── worker/            # 进程入口：job 轮询 + 提醒调度
│   └── tests/
│       ├── unit/
│       ├── integration/       # 真 PG（compose 起）
│       └── fixtures/          # 样本 PDF、解析黄金输出
├── frontend/
│   ├── package.json
│   ├── src/
│   │   ├── api/               # 由 OpenAPI 生成的类型 + 请求封装
│   │   ├── components/        # PdfViewer、EvidencePanel、LabTable、TrendChart、ReminderCard
│   │   ├── views/             # Home、Members、MemberDetail、Documents、Review、QA、Reminders、Settings
│   │   ├── stores/            # Pinia：session、members、qa、notifications
│   │   └── styles/
│   └── tests/
├── models/
│   ├── embed/                 # FastAPI + FlagEmbedding，/embed
│   └── rerank/                # FastAPI + FlagEmbedding，/rerank
├── infra/
│   ├── postgres/              # init.sql（扩展、text search config、词典）
│   ├── nginx/                 # 静态托管 + /api 反代
│   └── docker/                # 各服务 Dockerfile
├── eval/
│   ├── dataset/               # qa_v0.jsonl、refusal_v1.jsonl
│   ├── baseline/              # 基线报告
│   ├── reports/               # 每次运行输出
│   └── runner.py
├── scripts/                   # backup.sh、restore_check.sh、seed_demo.py
└── data/                      # gitignore：files/ derived/ backups/
```

### 2.1 每个目录的 README / AGENTS 写什么

PRD 第 3 条要求"每个文件夹"都有说明。执行口径：**M0 只给已存在代码的目录写 README/AGENTS**，`backend/app/ingest|retrieve|qa|schedule`、`models/embed|rerank|ocr`、`backend/eval` 等在 M1 落地前不建空目录——空目录在 git 里不存在，写了文档也没有对应代码可读。每个目录创建时先写 README/AGENTS 再写代码。

M0 已建：`backend/`、`backend/app/`、`backend/app/api/`、`backend/app/core/`、`backend/app/store/`、`backend/tests/`、`frontend/`、`infra/`、`eval/`、`models/`、`scripts/`，每个含 `README.md`（中文）、`AGENTS.md`（英文）、`AGENTS_zh-CN.md`（中文备份）。父层只概述直接子目录。

| 目录 | README.md 重点 | AGENTS.md 重点 |
| --- | --- | --- |
| `backend/` | 三种进程（api/worker/迁移）、Python 版本、命令 | 依赖方向、禁止事项（不在 api 里加载模型） |
| `backend/app/api/` | 路由清单与鉴权约定 | 新增端点必须同步 OpenAPI 与前端类型 |
| `backend/app/store/` | 表与仓储函数 | 迁移规范、禁止 `create_all`、索引变更需评测 |
| `backend/app/ingest/` | 五阶段流水线与幂等键 | 解析器接口契约、fixture 要求 |
| `backend/app/retrieve/` | 三路召回与参数 | 改参数必须跑 eval-fast |
| `backend/app/qa/` | 图结构与节点职责 | 提示词英文、拒答模板冻结、引用必须校验 |
| `backend/app/schedule/` | 规则/occurrence/delivery | 假时钟测试、幂等约束 |
| `frontend/` | 技术栈、页面地图、SSE 约定 | 状态四态（loading/empty/error/offline）、类型生成 |
| `models/` | 两个模型服务的接口与显存要求 | 模型版本变更要重算向量、写 `model_rev` |
| `infra/` | 服务、端口、卷、初始化脚本 | 改 compose 必须能 `make up` 一次起 |
| `eval/` | 数据集版本、运行方式 | 题面只增不改，gold 变更走新版本 |
| `scripts/` | 备份/恢复/演示数据 | 破坏性脚本必须带 `--yes` 与 dry-run |

## 3. 依赖与版本

| 层 | 依赖 | 版本策略 |
| --- | --- | --- |
| 运行时 | Python 3.12、Node 22 LTS | 锁定大版本；本地若为 3.14 需与 CI 双向验证 |
| Web | FastAPI、uvicorn、pydantic v2、sse-starlette | 次版本内浮动 |
| 数据 | SQLAlchemy 2.0、Alembic、psycopg 3、pgvector-python | 精确锁定 |
| 编排 | langgraph、langgraph-checkpoint-postgres | 精确锁定（API 变动频繁） |
| 解析 | PyMuPDF、Pillow、pikepdf、python-dateutil | 精确锁定 |
| 前端 | Vue 3.5、Vite、TypeScript、Pinia、pdf.js、ECharts、Element Plus | 次版本内浮动 |
| 模型 | FlagEmbedding、torch（CPU/GPU 两版镜像） | 镜像内锁定 |
| 数据库 | PostgreSQL 16 + pgvector 0.8 + pg_jieba | 镜像标签固定 |

不引入：Redis、Celery、Elasticsearch、LangChain 全量包（只装 langgraph 相关）、任何前端 UI 框架的全家桶。

## 4. 里程碑

### M0 骨架与契约（1 周）—— 已完成

原计划与实交付对照：

| 原计划 | 状态 | 说明 |
| --- | --- | --- |
| 仓库结构 + 每个目录 README/AGENTS | 完成 | 11 个目录各 3 份文档；空目录留给 M1 |
| `compose` 起 db/api/web，`alembic upgrade head` 建表 | 完成 | db 用 `pgvector/pgvector:pg16`；api 镜像内先跑迁移再起 uvicorn；web 由 nginx 托管构建产物并反代 `/api` |
| 登录、成员 CRUD、健康检查 | 完成 | 初始化家庭（仅零用户时）→ 登录（5 次失败锁 10 分钟）→ 登出；成员列表/新增/改/软删除（需姓名确认）；`/healthz` 含数据库探测 |
| `/metrics` | 推迟到 M1 | M0 没有可观测的业务指标，Prometheus 端点等解析链路有吞吐后再加 |
| OpenAPI 快照 + 前端类型生成脚本 | 降级 | 现由 `/api/openapi.json` 提供契约，前端类型手写；M1 引入 `openapi-typescript` 并加 CI diff |
| `ingest` 空壳跑通状态机 | 推迟到 M1 | 流水线与表结构耦合（`document`/`chunk`/`lab_result`），空壳会先固化错误抽象 |
| 3 份 PDF fixture | 推迟到 M1 | 目录与收录规则已写（`backend/tests/fixtures/README.md`），样本随解析器一起进 |
| CI：lint、typecheck、unit、integration | 完成 | `.github/workflows/ci.yml` 三个 job：backend（ruff/mypy/pytest）、migration（upgrade→downgrade→upgrade）、web（vue-tsc+build） |

实际技术栈偏差：

- **Python 3.14 而非 3.12**：本机只有 3.14，已全部跑通；容器镜像固定 3.12。`pyproject.toml` 声明 `>=3.12`，两条路径都保留。风险点是 3.14 上第三方包的 wheel 覆盖，若 CI 用 3.12 而本地用 3.14，需保证两边都绿。
- **M0 未引入 Element Plus**：两个页面用原生 CSS。M1 做文档查看器时评估过，最终仍不引入：查看器只需要图片 + 绝对定位高亮，原生 CSS 足够，少一个主题体系要维护。
- **Node 22 而非 20 LTS**：本机 22，Vite 5 支持。
- **pg_jieba 未进 M0 镜像**：`init.sql` 检测到扩展缺失只 NOTICE 跳过；`infra/postgres/Dockerfile` 提供编译版，M1 做中文全文检索时切换。
- **前端在 M0 末按新准则重做了一遍**：社区调研后新增 [11-frontend-guidelines.md](11-frontend-guidelines.md)，据此把前端从"顶部栏 + 表格"改成"侧栏 Shell + 成员卡 + 原生 dialog"，并把 `window.prompt` 换成带确认词的对话框。改动只在样式与交互层，接口与类型未变，21 个后端测试不受影响。

退出条件复核：`make db-up && make migrate && make test` 全绿（21 passed），`/api/docs` 可打开，`/healthz` 返回 `{"status":"ok","db":"ok"}`，`npm run build` 通过（110 kB JS / 43 kB gzip）。`make up` 已实测：api/web 镜像构建成功，三个容器 healthy，经 nginx 走通 bootstrap → me → 建成员 → 列表 → 登出；迁移在一次性库上跑通 upgrade → downgrade base → upgrade。CI 尚未在 GitHub 上实跑。

### M1 可用闭环（3 周）—— 已完成（M1.1 确定性版）

原计划产出：

- 上传 → 文本层解析 / OCR → 指标抽取 → 分块 → 嵌入 → 索引 → 待确认。
- 原文查看器 + bbox 高亮。
- 问答：narrative 路径（混合检索 + 重排 + 生成 + L1 引用校验）、structured 路径（趋势/异常/最新值）。
- 拒答：五类模板 + 急症直达。
- 手动提醒 + 站内通知。
- 评测：20 条子集 + 全部拒答用例进 CI。

实交付对照：

| 原计划 | 状态 | 说明 |
| --- | --- | --- |
| 上传 + 解析 + 指标抽取 + 分块 + 索引 | 完成 | `pymupdf` 抽文本层与块坐标；20 个常用指标词典（名称 + 别名 + 参考区间）；chunk 目标 320 字、上限 640；文档状态 `uploaded → parsed → indexed`，失败落 `failed` 并记 `error_code` |
| OCR | 推迟 | 无文本层（`char_count < 80` 或 CJK 占比 < 0.15）直接标 `needs_review / need_ocr`，界面说明"扫描件待识别"，不假装解析成功 |
| 向量嵌入 | 预留不启用 | `chunk.dense vector(1024)` 与 `model_rev` 列已建，本轮只写 `model_rev="none"`；本机没有 bge-m3 服务 |
| 混合检索 + 重排 | 降级为字面召回 | `pg_trgm` 的 `similarity()` + `ILIKE` 多词命中，取 20 条；不引入 zhparser/pg_jieba，也没有 reranker |
| structured 路径 | 完成 | 按指标分组给"共 N 次、最近一次值/区间/高低、最早一次对比"，附 L1 引用（行级 bbox） |
| narrative 路径 | 抽取式模板 | 每个命中块抽一句原文，最多 3 篇，句末挂 `[Sx]`；答案由模板拼接，不调用 LLM |
| 引用校验 | L1 | 引用只允许来自本次命中的行/块，`bbox` 来自解析结果；没有 NLI/蕴含校验（L3） |
| 五类拒答 + 急症直达 | 完成 | 守卫在检索之前短路，顺序 急症 → 诊断 → 用药 → 法律 → 第三方；拒答不带引用 |
| 原文查看器 + bbox 高亮 | 完成 | 后端把 PDF 每页渲染成 PNG 并缓存，前端按百分比叠 bbox；不用 pdf.js |
| 手动提醒 + 站内通知 | 推迟到 M2 | `reminder/occurrence/delivery` 表未建，侧栏"提醒"仍是占位 |
| 评测 20 条进 CI | 完成 | `backend/eval/m1_questions.json` + `tests/integration/test_eval_m1.py`，随 `pytest` 跑 |
| SSE 流式回答 | 推迟 | `POST /api/qa/ask` 一次性返回 JSON，契约见 docs/06 4.3 留到有生成模型时再接 |

为什么是"确定性版"：

这台机器没有 bge-m3、bge-reranker、PaddleOCR，也没有任何 LLM API Key。硬造一个假模型只会把接口和状态机带偏，所以本轮**先把契约做实、把模型位留空**：

- 表结构、状态机、引用协议按 docs/04/05/06 落地，后面接模型只换内部实现；
- 检索先靠字面命中，答案用模板抽取，`Answer.degraded=true` 明示"模型链路未启用"；
- 代价是召回怕改写（"血脂高不高"未必命中"总胆固醇"），答案不会归纳，只能复述原文。这两点等向量与重排接上后再评估，不在 M1 假装解决。

已知欠账：

- 会话仍无法服务端吊销（见 11.1），M1 没动。
- 文档详情一次性返回全部指标，报告页数多时未分页；M2 再按页拉取。
- 页图缓存在 `data_dir/preview/`，没有清理策略，靠备份脚本一起带走。

验收证据：

- `make test` 55 passed（M0 21 + M1 文档/问答/评测 34），`make lint`、`make typecheck` 通过。
- 评测子集 20/20 通过；五类拒答各一条且引用为空。
- 迁移在一次性库上 `upgrade → downgrade base → upgrade` 通过（含 `vector`/`pg_trgm` 扩展）。
- 浏览器实测：登录 → 导入 PDF → 自动抽出 3 项指标 → 原文页图 + bbox 对齐 → 确认入库 → 问"肌酐是多少"得到带 [1] 的回答 → 点来源跳原文并高亮 → 急症提问触发 120 提示 → 无依据提问给出"换个问法 / 去导入报告"。
- `npm run build` 通过（148 kB JS / 56 kB gzip）。

### M2 好用（2-3 周）

产出：

- 指标趋势图、就诊时间线、费用汇总与发票对账。
- 多轮与指代、成员切换清空证据。
- agent 建议提醒（出院小结/门诊病历/处方）+ 冲突检测。
- 浏览器通知、静默时段、错过汇总。
- 引用 L2（span 定位）。
- 50 条全量评测接入夜间任务。

实交付对照：

| 原计划 | 状态 | 说明 |
| --- | --- | --- |
| 提醒闭环（M1 欠账） | 完成 | `0003_m2_reminders` 建 `reminder/occurrence/delivery/conversation/message`；RRULE 用 `python-dateutil` 展开 `now-1d ~ now+60d`，`UNIQUE(reminder_id, due_at)` 幂等 |
| 站内通知 | 完成（懒 sweep） | 读写接口触发 sweep：到期 pending 认领为 `sent` 并写 `delivery`；顶部铃铛 60 秒轮询未读，点开可标已读 |
| 完成 / 跳过 / 顺延 | 完成 | `POST /occurrences/{id}/action`；顺延 1 小时回到 `pending`，到点重新投递 |
| 暂停 / 恢复 / 删除规则 | 完成 | `PATCH/DELETE /reminders/{id}`；改规则只清未来 pending，不回溯历史 |
| 指标趋势图 | 完成（最小） | 成员概览页按指标画 SVG 折线 + 参考范围带；只有 ≥2 个数值才画线，单点只显示最新值 |
| 就诊时间线 | 完成（文档时间线） | 按 `doc_date` 倒序列文档并链到原文；没有独立"就诊事件"表，影像/病历混在文档类型里 |
| 最新指标 | 完成 | 每个指标取最近一次，偏高/偏低着色，点进原文对应页 |
| 多轮与指代 | 完成（规则版） | `conversation/message` 落库；问题无指标名且含"他/她/这个/那项"时，回看最近 6 条用户消息里的指标并改写问题；回答带 `context_note` 说明承接自哪一项 |
| 成员切换清空证据 | 完成 | 前端切成员即清空会话；后端 `conversation.member_scope` 绑定成员，跨成员复用返回 404 |
| 费用汇总 / 发票对账 | 推迟 | 没有发票/账单解析，`invoice/billing` 只是 `doc_type` 占位；不造没有来源的金额字段 |
| agent 建议提醒 | 推迟 | 没有 LLM 从出院小结抽建议；`source='agent'` 与 `proposed` 状态留在表里，等模型接入再填 |
| 冲突检测 | 推迟 | 依赖 agent 建议，本轮没有可检测的对象 |
| 浏览器通知 | 降级为站内铃铛 | Web Push 需要 VAPID、Service Worker 和 HTTPS，本地部署不满足；先用轮询铃铛 |
| 静默时段 | 推迟 | 站内铃铛若静默，用户就彻底看不到；等有推送通道再按 22:30–07:00 抑制 |
| 错过汇总 | 部分 | 到期 6 小时未处理标 `missed`，列表标"已错过"；没有日报/汇总卡片 |
| 引用 L2（span 定位） | 未做 | 仍是 L1：整行/整块 bbox，没有字符级 span 偏移 |
| 50 条全量评测 | 完成 | `m1_questions.json` 20 条 + `m2_questions.json` 30 条，`test_eval_m1.py` 参数化跑 50 条 |
| 夜间任务 | 完成 | `.github/workflows/nightly-eval.yml` 每天 18:30 UTC 跑 50 条，上传 junit 报告与一行汇总 |

为什么这么切：

M2 清单里只有提醒、概览、多轮、评测能在这台机器上确定性验收。费用对账要有发票解析，agent 建议和冲突检测要有 LLM，Web Push 与静默时段要有推送通道，L2 要有字符级对齐——这些都不具备。按 M1 的惯例，**能验收的先做实，缺基础设施的显式登记为偏差**，而不是造一个演示不了的空壳。

代价与已知欠账：

- 提醒靠接口触发 sweep，没有常驻调度。没人打开页面时不会"准时"投递；站内通知本来也要用户在场才有意义，但这意味着"到点必达"只是近似。
- 顺延没有次数上限。docs/07 要求 ≤3 次，`occurrence` 没有 `snooze_count` 列，本轮先不拦，避免为一条规则再加一列迁移。
- 规则只从界面产生 `FREQ × INTERVAL × COUNT`；`UNTIL`、`BYDAY` 能存能展开，但表单不提供，避免用户写出看不懂的组合。
- 指代消解是关键词回看，不是模型理解。"那它呢"能接上，跨两轮的"刚才那个高的指标"接不上。
- 评测里"报告是什么科做的""化验单最后一行写了什么"这类弱词问法仍会 `no_answer`，是字面召回的老问题，没有为评测去硬编码同义词。

验收证据：

- `pytest` 95 passed（M0 21 + M1 34 + M2 提醒 5 / 概览 2 / 多轮 3 / 评测 30），`make lint`、`make typecheck` 通过。
- 50/50 评测通过；`m2_questions.json` 覆盖指标换说法、建议类叙述、五类拒答变体、无依据提问。
- 迁移在 `fhk_mig` 上 `upgrade → downgrade base → upgrade` 通过；`occ_due` 部分索引存在。
- `npm run typecheck`、`npm run build` 通过（170 kB JS / 62 kB gzip）。
- 浏览器实测：新建"晚饭后吃降压药"→ 到点铃铛显示 1 → 点"完成"后归零、列表出现空态；导入第二份 2026-06 化验单后概览出现肌酐 112→98 的趋势线与参考带；问"肌酐是多少"再问"那它的参考范围呢"，回答标注"按上一轮提到的「肌酐」理解"；切到王小雨后会话清空。

退出条件：M2 门禁全项达标；连续 3 天夜间评测无回退。

### M3 接入本地模型（向量 / 重排 / LLM / OCR）—— 已完成

产出（任务书定义的四块 + 环境）：

- 向量检索：导入流水线批量 embed 写 `chunk.dense + model_rev`；问答侧 dense + 字面双路召回、RRF 融合、过滤全下推 SQL；HNSW 索引（迁移 0004）。
- 重排：独立进程 `make rerank`（bge-reranker-v2-m3），召回 → 重排取 top 8；超时/离线退回融合原序。
- LLM 生成：narrative 路径走 Ollama `/api/chat`，证据约束 + 每事实句 `[Sx]` + 服务端引用校验（L1/L2），不过则回退模板；证据不足由模型输出空 citations 裁决 no_answer；structured 路径保持确定性数值。
- OCR：RapidOCR 逐页路由（文本层薄 → 渲染 300 DPI → 行框聚类 → 映射回 PDF 点坐标），复用指标行识别，产出仍全部待确认。
- 环境：docker compose db（pgvector 镜像，55432）；根目录 `.venv`（pip + 阿里云镜像安装，`uv pip` 在本机会被杀，见 `docs/10` 第 9 节）；模型客户端集中在 `app/models/`。

实交付对照与偏差：

| 原计划口径 | 状态 | 说明 |
| --- | --- | --- |
| 双轨索引（dense + sparse）+ RRF 三路 | 部分 | sparse 路缺席：无稀疏向量模型，`sparsevec`/`tsv` 列仍未建（docs/06 M3 注记）；dense+lexical 两路融合 |
| `min_rerank_score` 绝对门控 | 废除 | 实测 bge 在单 chunk 语料上命中类 0.002–0.38、不存在类 ≤0.024，任何绝对阈值双向都分不开；"有没有答案"由生成节点的 sufficiency 输出裁决（docs/05 第 4.3 节 M3 注记） |
| 重排模型 Qwen3-Reranker-0.6B | 否决 | 打分头加载三坑（FlagEmbedding 随机头 / transformers v5 静默初始化 / LogitScore 无界输出），实测校准不过；改 bge-reranker-v2-m3，数据在 docs/05 |
| `iterative_scan` 过滤感知扫描 | 推迟 | 单家庭 chunk 量级千级，测不出收益；20 万 chunk（NFR-04）再按 docs/05 4.1 开启 |
| 查询改写节点（rewrite/grade） | 合并 | 查询不改写；grade 语义并入 generate（空 citations = 证据不足），verify 失败重试 1 次内置于生成 |
| `app/worker` 常驻进程 | 未建 | 导入仍是请求内同步（M1 口径）；OCR/embed 耗时在本机可接受，worker 留给后续里程碑 |

验收证据（本机实测，2026-12-01）：

- `pytest` 112 条全绿（M2 的 95 + 新增 17：RRF 3、引用校验 9、向量链路 4、OCR 1），`ruff`、`mypy app` 干净。新增用例在 Ollama/DB 不可用时跳过，不用 mock 顶替。
- 50 条评测 50/50（含五类拒答与 no_answer）；`npm run typecheck` 通过。
- 改写问法对比（`backend/eval/m3_paraphrase.json`，12 条，报告 `eval/reports/m3_paraphrase_20261201T140814Z.md`）：纯字面 Hit@8 = 4/12，向量 = 12/12，向量+重排 = 12/12（单文档语料上候选唯一，重排不改变名次，其价值在门控与多文档排序）。
- 延迟 P50（本机 arm64，冷/热）：embed 单查询 28/14ms、批量 32 条 1283/1190ms（≈37ms/条）；检索（dense+RRF，含查询 embed）64/18ms；重排 30 对 1130/416ms；生成（单证据、~150 字输出）6856/5976ms。端到端叙述问答热跑 ≈ 7s，主要是 14B 生成。
- 端到端：扫描件（纯图片 PDF）上传 → OCR 出 3 项指标待确认 → 确认 → 问"肌酐"得结构化回答，引用 bbox [68.9, 164.2, 594.6, 181.2] 落在页内；问"血脂高不高"（无字面命中）经向量召回 + 生成回答"总胆固醇 6.8 … 血脂偏高 [S1]"，`degraded=false`；点引用回页图 + bbox 高亮可用。
- 引用校验：坏句柄（[S9]）与无法定位的 quote 均被拦下并整段回退模板（单元测试 + 实跑演示）。
- 降级：Ollama 不可用时问"血脂高不高"返回 200 + `degraded=true` + note"向量模型暂不可用，本次仅按字面命中检索。"，不 500；结构化问题不受影响；恢复后 `degraded=false`。

代价与已知欠账：

- 生成是延迟大头（P50 ≈ 6s/问）；本机单机单家庭可接受，换更小模型或投机采样是后续优化项。
- 重排打分口径随模型/版本漂移，门控已不依赖绝对阈值，但排序质量仍受模型影响——50 条评测与改写问法对比集是回归门禁。
- OCR 对 11pt 小字的数字偶有全半角/空格误识别（已在引擎出口做 NFKC + 数字组拼接清洗）；识别失败的字段落待确认，不自动入档。
- bge 与 Qwen3 的模型文件不进 git（2.2GB + 1.2GB，走 ModelScope/hf-mirror 下载，`models/rerank/README.md` 有命令）；`data/` 已在 `.gitignore`。

### M4 设置页与家庭级模型配置 —— 已完成

产出：

- 存储：迁移 `0005_m4_app_setting` 建 `app_setting`（household 唯一、`config` JSONB 只存与 env 默认的差集、`revision` 乐观锁、`updated_by/at`）；无行 = 全走 env 默认。
- 服务：`app/settings/`（schema / service / reindex）。`load_config` 合并 env 默认 + DB 差集并标注逐字段来源；`save_config` 同配置不 bump、revision 冲突 409；`test_config` 分组并发测试，单项超时不超过该组配置。
- 注入：Ollama/Rerank 客户端按 `(household_id, revision)` 缓存，保存后旧客户端关闭替换，下一条请求生效；`chat()` 温度、rerank `top_n/candidate_k`、OCR 阈值/DPI、检索 k 值全部从配置取。`qa/service`、`retrieve/search`、`qa/generate`、`ingest/pipeline` 不再读 `get_settings()` 的模型位。
- API：`/api/settings/models` GET/PUT + `/models/test` + `/models/reindex`（POST/GET），全部 `require_owner`；公网 base_url 未开 `FHK_ALLOW_EXTERNAL` 时 400。
- 向量隔离：dense 只取 `chunk.model_rev == 当前 embed.model`；模型更换后重建完成前标 `embedding_stale` 字面降级（不混用旧向量）；`POST /models/reindex` 后台分批重嵌，状态机 idle/running/done/failed，同家庭同时一个任务。
- 前端：`/settings`（ownerOnly 路由守卫 + 侧栏入口仅 owner 可见）；五组卡片（嵌入/重排/生成/OCR/检索参数）、状态点、逐字段来源、测试连接、恢复默认、底部保存栏 + toast；embed 模型变更黄色提醒 + 重建进度；公网地址红字隐私警告。

实交付对照与偏差：

| 任务书口径 | 状态 | 说明 |
| --- | --- | --- |
| A–D 组可改、E 组（检索参数）可只读 | 全量可改 | k 值管线本就从参数走，开放成本与只读相同 |
| `api_key` 预留（加密存储） | 未做 | 本地 Ollama 无 key；schema `extra="forbid"`，后续加字段即迁移差集，不留半成品 |
| 重建索引进度持久化 | 进程内存 | 单进程部署够用；重启回 idle，未完成 chunk 仍被 model_rev 过滤，重新触发即续跑 |
| `final_k` 与 `top_n` | 两个旋钮 | `top_n` 管重排输出，`final_k` 管进答案上限（重排关闭时也生效）；默认都是 8 |

验收证据（本机实测，2026-12-03）：

- `pytest` 169 条全绿（M4 的 143 + 新增 26：删除/页数上限/抽取与日期回归），`ruff check app tests`、`mypy app`、`npm run typecheck`、`npm run build` 干净。
- 迁移 `0005` 在 docker db 上 upgrade/downgrade/upgrade 通过。
- 集成覆盖：owner GET/PUT/test 200；member/viewer 403；未登录 401；非法字段 400；公网 URL 400；相同配置不 bump；revision 冲突 409；死端口重排测试失败但可保存；embed model 变更后 dense 隔离 + `embedding_stale` 降级 + 重建后恢复。

代价与已知欠账：

- 重建状态在进程内存，多进程部署（多 uvicorn worker）会各有一份——当前单进程部署不受影响，上 worker 时挪进 `job` 表。
- 设置页健康探测每次 GET 都打一轮（并发、单项 ≤2s）；本机延迟可忽略，远端端点慢时页面加载会上限 2s。
- member/viewer 的"我的偏好"（如每成员默认成员筛选）不在本期范围，`app_setting` 只有家庭维度。

### M5 安全修复（2026-12-03）—— 已完成

- 参考区间/单位：`parse_line` 不再回退到词典默认值；缺区间 `flag=unknown`、缺单位 `unit=NULL`（docs/04 第 6.1 节 M5 注记）。
- 拒答：补“加到/改成/赔多少/查某人”等文档原例；`是不是偏高/正常` 按数据问题放行，不再误判为诊断。
- 审计：新增 `audit_log`（迁移 `0006_audit_log`），写登录/初始化/上传/删除/确认/问答/设置变更；只记 id、计数与字段名。
- 未确认标注：`citations[].unconfirmed` + `note` 提示“尚未确认的自动识别”，结构化路径按引用来源文档统一判断。
- 测试：`test_guard.py`、`test_analyte.py` 补缺失区间/单位用例，`test_audit.py` 覆盖六类动作；新增 19 条，全量 188 条通过。

### M5.1 契约对齐（2026-12-04）—— 已完成

- 决策口径：docs/03–09 各自新增“实装差异与决策”表，三档标注 `代码已实现` / `文档已修改（和代码对齐）` / `文档保持不变（待修改代码）`，不再只把差异留在本文。
- 代码改动（对齐契约）：提示词加第 7 条（`<evidence>` 内指令视为数据，`tests/unit/test_prompt.py`）；`lab_rows` 改为按 `measured_at` 倒序截断，长病史不再丢最新记录（`test_lab_rows_order.py`）；命中指标但 0 行时直接 `no_answer`，不退回向量检索；结构化回答不再固定只答 2 项，命中几个指标就展开几个（上限 10），超限才提示“另有 N 项未展开”；`next_due` 由 3 次改为 5 次（对齐 FR-18）；删除文档连带删除派生提醒（对齐 AGENTS 删除硬规则与 docs/01 验收第 10 条）。
- 文档收敛：`lab_result/analyte` 的 DDL 改为实际字段与 `high/low/normal/unknown`；路由表、错误码表按实装重写；未建表（`clinical_event/medication/cost_item/invoice/job/ingest_run/qa_trace/message_citation`）在 06 §2.8 集中登记；docs/08 明确 v1 门禁是 50 条烟测，指标门禁未启用。
- 测试：新增 6 条，全量 194 条通过；ruff / mypy / 前端构建通过。
- 未解决：`member_scope=all`、逐项忽略/确认记录、趋势表与折线、费用/用药结构化、docs/08 指标门禁与基线、PIPL 单独同意与会话吊销，均按 `文档保持不变（待修改代码）` 登记，不当作已完成。

### M5.3 功能补口（2026-12-04）—— 已完成

- FR-10 文档库：`GET /documents` 支持 `doc_type/from/to/q/page/size`，返回分页结构；前端加关键词、类型、日期筛选与翻页。
- FR-11 全家范围：`AskIn.member_scope=self|all`；结构化与叙述路径都按可访问成员集合检索，引用与结论标注成员归属；前端加“全家”切换。
- FR-04 逐项处置：`PATCH /documents/{id}/results/{result_id}` 支持 `review_status=confirmed/rejected/pending`，记录 `confirmed_by/confirmed_at`，首次人工修改保存 `original_value`；前端每行可确认、忽略、恢复。
- FR-16 趋势：结构化回答返回 `series`（按成员/指标/单位分组，单序列最多 24 点），前端渲染表格 + 折线；跨单位仍不合并。
- 检索安全：取回 chunk 后按可访问成员集合二次过滤，范围外命中丢弃并记日志。
- 回收站：删除改为软删除，7 天内可在 `/documents/trash` 恢复或立即 `purge`；过期清理由列表/上传请求触发；彻底删除时才删派生提醒。
- 批量上传：前端一次可选 ≤20 份，逐份调用单文件接口并显示逐份结果；后端接口仍为单文件。
- 会话吊销：`app_user.session_epoch` + `POST /auth/logout-all`，旧 Cookie 立即失效。
- 可观测：新增 `qa_trace`（候选、分数、引用、降级，保留 30 天）与 `ingest_run`（页数、字符数、指标数、平均置信度、耗时、状态）。
- 查看器：支持 50%–300% 缩放、90° 旋转与复位，bbox 随页面一起变换。
- 迁移：`0007_review_session_trace`、`0008_ingest_run`。测试新增 12 条，全量 202 条通过；ruff / mypy / 前端 typecheck + build 通过。

### M6 异步任务、LangGraph/SSE 与评测门禁（2026-12-04）—— 已完成

- 任务队列：`job` 表（迁移 `0009_job`）+ `app/jobs/queue.py`；`FOR UPDATE SKIP LOCKED` 认领，失败按 2^n 秒退避重试（默认 3 次），`dedupe_key` 部分唯一索引防重复解析。
- worker：`python -m app.jobs.worker` 常驻处理 `ingest`，每 30s 对全部家庭 sweep 提醒；`--once` 供测试/定时任务。compose 增加 `worker` 服务，api 设 `FHK_JOB_MODE=worker`。
- 上传：worker 模式返回 202 + `job_id`，`GET /api/jobs/{id}` 查状态；inline 模式（本地默认）在请求内跑完，返回 201，行为与 M5 一致。
- LangGraph：`app/qa/graph.py` 五节点状态图 `guard → route → retrieve → generate → finish`；`service.ask()` 只做入口，结构化/叙述/拒答逻辑不变。
- SSE：`POST /api/qa/ask/stream` 下发 `route/evidence/token/citation/warning/done`，`done` 带完整 `result`；token 按 24 字分块（生成完成后），前端用 fetch 流读取；保留一次性 JSON 端点。
- 评测：`backend/eval/corpus.py` 定义 6 份合成报告（2 成员、跨年份、门诊记录），`build_dataset.py` 生成 50 题（30 结构化 / 10 叙述 / 10 拒答）；`runner.py` 按 gold 词解析 chunk、计算 Recall@10、MRR@10、证据精确率@5、拒答准确率与误拒率，写 `eval/reports/*.json|md`。
- 门禁：`make eval`（Recall≥0.85、MRR≥0.70、拒答≥0.95），`make eval-compare BASE=eval/baseline/m6.json`（任一门禁指标下降 >0.02 失败）。基线：Recall 1.0000、MRR 0.9625、拒答 1.0000、证据精确率 0.2662（6 份报告 / 11 chunk）。
- 测试：新增 `test_jobs.py`、`test_eval_metrics.py`、SSE 用例；全量 209 条通过；ruff / mypy / 前端 typecheck + build 通过。

### M7 逐 token 流与延迟门禁（2026-12-04）—— 已完成

- 生成流：`OllamaClient.chat_stream` 用 `stream=true`（仍 `format=json`），逐行解析 `/api/chat` 的 NDJSON；首片之后不再重试，避免同一段正文下发两遍。
- 解码：`app/qa/stream.py::AnswerStreamDecoder` 从 JSON 里增量解出 `answer_md` 字符串值，处理 `\n`、`\t`、`\uXXXX` 与跨分片转义；`citations` 排在 `answer_md` 前面时先跳过再定位。末尾半个句柄（`[S`）压住不发，等下片补齐。
- 校验：句柄白名单边解边判，越界立即中止 → 模板摘录兜底；流结束后仍跑完整 L1 + L2（quote 定位）。正文与已下发内容不一致时下发新事件 `reset` 整体覆盖。
- 事件：`done` 增加 `first_token_ms`；`api/qa.py` 透传 `reset`；前端 `AskView` 收到 `reset` 直接替换 `partial.answer`。
- 延迟门禁：`backend/eval/latency.py` + `make perf`（假模型，默认 20 次；`RUNS=` 可调），断言首字 p95 ≤ 2.5s、端到端 p95 ≤ 8s；`make perf-real` 出真模型参考值。阈值可用 `FHK_TTFT_P95_MS` / `FHK_TOTAL_P95_MS` 覆盖。
- 实测（macmini，10 次，假模型）：首字 p50 288ms / p95 306ms；端到端 p50 919ms / p95 939ms；`make perf` 退出码 0。
- 测试：`tests/unit/test_stream_decode.py` 6 条（跨分片、转义、半个句柄、越界句柄、citations 前置、非字符串 answer_md）；`tests/integration/test_stream_latency.py` 2 条（增量下发与首字早于完成、越界句柄触发 reset）。全量 **217 passed**；ruff / mypy 干净。
- 仍未做：模型侧逐 token 透传之外的质量校验（L3 蕴含）、真模型延迟门禁、20 万 chunk 压测。

### M6 范围外：PIPL 同意流程（明确延后，2026-12-04）

- 决策：本轮不做单独同意，不建 `consent` 表、不加只勾选不校验的 UI。理由与完整验收点见 `docs/09-security-privacy.md` 第 12 节“PIPL 同意流程：暂缓说明”。
- 触发条件：准备给本人/家人以外的真实用户使用，或对外交付、部署到非本人控制的机器。
- 届时一次性完成：`consent` 表与迁移、四个处理入口的服务端校验、撤回与删除编排、版本化告知文本、未成年人监护人同意、PIA 记录。
- 在此之前，`docs/09` 的 E1/E2 保持“未实现”，不得在 README 或部署文档里声称已满足 PIPL 同意要求。

### M5.2 文档卫生（2026-12-04）—— 已完成

- 补齐目录镜像：`docs/AGENTS_zh-CN.md`；`frontend/src/README.md` + `AGENTS.md` + 中文镜像；`eval/dataset`、`backend/tests/fixtures` 的 `AGENTS.md` 与中文镜像。
- 修失效引用：设置模块注释里的 `docs/06 第 4.7 节` 改为 `4.2.3`；`retrieve/search.py` 删除已废除的 `min_rerank_score` 门控说明；docs/10 去掉不存在的 `compose.gpu.yml` 与 `eval/runner.py`。
- 命令对齐：`AGENTS.md` / `AGENTS_zh-CN.md` 的 `make eval` 改为 `make eval-fast`，并写明指标门禁未启用；`make seed-dict` 从空操作改为实际补齐词典（幂等）。
- README 架构图去掉 worker/LangGraph，标注为目标设计；docs/README 增加“03–09 每篇末尾有实装差异表”的提示。
- 验证：测试库删掉 `ua` 后 `make seed-dict` 补 1 项，再跑补 0 项。

总计约 8-10 周（单人全职）。若只能业余投入，按 1.6 倍估算。

## 5. 测试策略

| 层 | 工具 | 范围 | 何时跑 |
| --- | --- | --- | --- |
| 单元 | pytest | RRULE 展开、区间解析、RRF 融合、引用校验、拒答规则 | 每次提交 |
| 集成 | pytest + 真 PG（compose） | 上传→索引全链路、检索 SQL、提醒展开与 sweep | 每次提交 |
| 黄金解析 | pytest + fixture | 5 份样本 PDF 的结构化输出逐字段比对 | 改 parser/extractor 时必跑 |
| 契约 | OpenAPI diff + 前端 `vue-tsc` | 端点/字段变更 | 每次提交 |
| 评测 | `make eval-fast`（50 条烟测）+ `backend/eval/compare_retrieval.py` | 路由 / 子串 / 拒答 / 无答案；指标门禁未启用 | 每次提交 |
| E2E | Playwright（可选） | 上传→确认→提问→点引用→建提醒 | 发布前 |

测试数据纪律：

- 只用合成或彻底脱敏的样本；真实报告不得进 git（`tests/fixtures/README.md` 写明来源与脱敏方式）。
- 所有时间相关测试注入 `now()`，禁止 `sleep`。
- 集成测试用独立 schema，跑完 truncate，不污染开发库。

## 6. CI 流水线

```
push / PR
 ├─ lint        ruff + eslint + prettier check
 ├─ typecheck   mypy + vue-tsc
 ├─ unit        pytest -m "not integration" + vitest
 ├─ integration docker compose up db → alembic → pytest -m integration
 ├─ eval-fast   20 条 + 拒答全集（无 LLM，mock judge）
 └─ build       api/worker/web/embed/rerank 镜像
nightly
 ├─ eval-full   50 条 + LLM judge
 ├─ pip-audit / npm audit
 └─ 报告归档到 eval/reports/
```

合并要求：以上全绿 + 若触及检索/提示词，PR 描述里贴 `eval-fast` 前后对比。

## 7. 配置

`.env`（全部有默认值，示例文件只含占位符）：

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `FHK_DB_URL` | `postgresql+psycopg://fhk:fhk@db:5432/fhk` | 数据库 |
| `FHK_DATA_DIR` | `./data` | 原件与缓存 |
| `FHK_BIND` | `127.0.0.1` | 监听地址，改非回环强制 HTTPS |
| `FHK_SECRET_KEY` | 无（必填） | 会话签名 |
| `FHK_EMBED_URL` | `http://embed:8081` | 嵌入服务 |
| `FHK_RERANK_URL` | `http://rerank:8082` | 重排服务 |
| `FHK_OCR_URL` | `http://ocr:8083` | OCR（可空） |
| `FHK_LLM_PROVIDER` | `none` | `none`/`ollama`/`openai_compatible` |
| `FHK_LLM_BASE_URL` / `_MODEL` / `_KEY` | 空 | 云端需显式配置 |
| `FHK_ALLOW_EXTERNAL` | `false` | 外部调用的总开关（默认关） |
| `FHK_TIMEZONE` | `Asia/Shanghai` | 家庭时区 |
| `FHK_LOG_LEVEL` | `INFO` | 日志级别 |

配置读取集中在 `core/config.py`（pydantic-settings），禁止散落 `os.getenv`。

## 8. 部署与运维

### 8.1 首次部署

```bash
git clone ... && cd family-health-management
cp .env.example .env && $EDITOR .env      # 必填 FHK_SECRET_KEY
make up                                   # 拉镜像/构建
make migrate
make seed-dict                            # 幂等补齐内置指标词典
open http://127.0.0.1:5173               # 注册 owner
```

GPU 可选：v1 没有提供 `compose.gpu.yml`；需要 CUDA 时自行覆盖 `embed`/`rerank` 镜像，并保持 `FHK_*` 端点不变。

### 8.2 升级

1. 备份（`make backup`，产出加密 dump + files 归档）。
2. `git pull` → `make migrate` → `make up`（滚动重启 api/worker）。
3. 若 `model_rev` 变化：`make reindex`（后台 job，重算向量，旧 chunk 标 superseded）。
4. 验证：`/healthz`、抽 3 条评测题手测。

### 8.3 备份与恢复

- 每日 03:00 `pg_dump -Fc` + `rsync data/files`，`age` 加密后存 `data/backups/`。
- 保留 7 日 + 4 周。
- 每月一次恢复演练：`scripts/restore_check.sh` 在临时库导入，校验表行数、chunk 维度、任取一份文档能打开。

### 8.4 监控

单机看三个地方：`/metrics`（队列深度、失败率、P95）、`ingest_run`（解析质量）、设置页"安全概览"（登录、导出、外部开关）。

## 9. 风险清单

| 风险 | 概率 | 影响 | 应对 |
| --- | --- | --- | --- |
| 体检报告模板差异导致抽取准确率不达标 | 高 | 核心功能打折 | 词典 + 模板黑名单 + 待确认兜底；先覆盖 3 家医院再扩 |
| 扫描件 OCR 质量差 | 中 | 结构化失败 | 只对文本层好的走自动入档，其余强制人工确认；提供"手动录入指标"入口 |
| 本地 LLM 效果/速度不够 | 中 | 回答质量或延迟 | 支持云端可选；无 LLM 时降级为原文摘录（已设计） |
| pgvector 过滤召回不足 | 中 | "有资料却说没有" | `iterative_scan` + 定向用例；仍不达标则评估 pg_search |
| 范围蔓延（做成问诊/社交） | 高 | 法律与工期风险 | PRD 的"不做清单"作为评审硬约束 |
| 单人开发工期 | 高 | 延期 | M1 严格砍到闭环；M2/M3 可按价值重排 |
| 医疗责任 | 低但严重 | 法律风险 | 拒答模板、免责告知、"仅供参考"不等于免责（09 文） |
| 真实数据进入仓库 | 中 | 隐私事故 | `.gitignore` + 提交前钩子 + fixture 审核 |
| 本机工具链坑（M3 实测） | 中 | 环境搭建反复 | `uv pip` 在本机会挂死退出 137——用 `python -m venv` + 阿里云镜像（venv 内 `pip.conf`）；hf-mirror 对 Xet 后端仓库（bge-reranker-v2-m3）超时——走 ModelScope 下载；transformers v5 破坏 Qwen3-Reranker 加载——锁 `<5`（详见 docs/05 第 4.3 节） |

## 10. 完成定义（DoD）

一个功能"完成"需要同时满足：

1. 代码实现 + 类型通过 + lint 通过。
2. 有单元或集成测试，覆盖率不低于所在模块均值。
3. 文档已更新（契约在 `docs/`，目录说明在对应 README/AGENTS）。
4. 涉及检索/提示词/分块的，附 `eval-fast` 结果。
5. UI 有 loading / empty / error / offline 四态。
6. 错误有机器可读的 `error_code`，用户看到的是人话。
7. 涉及敏感数据的，检查过日志无正文、无姓名。
8. 能在干净环境用 `make up` 复现。

## 11. 第一周的具体任务（可直接开工）

| # | 任务 | 状态 | 备注 |
| --- | --- | --- | --- |
| 1 | 建目录与全部 README/AGENTS | 完成 | 11 个有代码的目录，每个 3 份；空目录留给 M1 |
| 2 | `docker-compose.yml`：db、api、web | 完成 | api 容器启动时先 `alembic upgrade head` 再起 uvicorn；web 由 nginx 托管并反代 `/api` |
| 3 | `infra/postgres/init.sql`：扩展、`fhk_test` | 部分 | `vector` 与测试库已建；`fhk_zh` 与 `analyte` 词典表等 M1 有中文检索需求时再加 |
| 4 | Alembic 首个迁移 | 完成 | `0001_m0_init` 只含 household/app_user/member；document 等表随 M1 的解析链路一起进来，避免先固化错的字段 |
| 5 | 登录 + 成员 CRUD + `/healthz` | 完成 | 含 CSRF、登录失败锁定、owner/member 越权隔离、软删除确认 |
| 6 | CI 三个 job 跑通 | 完成（未实跑） | 文件已写：backend / migration / web；首次 push 后核对 |
| 7 | 收 3 份脱敏样本 PDF 进 `tests/fixtures/` | 推迟 | 收录规则已写在 `backend/tests/fixtures/README.md`，样本随解析器一起进 |

实际验收命令（本机已跑）：

```bash
make db-up && make migrate     # 0001_m0_init applied
make test                      # 21 passed
make lint typecheck            # ruff + mypy 干净
make up                        # 三个容器起，api healthy
curl 127.0.0.1:8000/healthz    # {"status":"ok","db":"ok"}
open http://127.0.0.1:5173     # 首次进初始化页，建家庭后进成员页
```

### 11.1 M1 开工前必须处理的技术债

1. **会话无法服务端吊销**：当前 SessionMiddleware 是签名的客户端 Cookie，登出只清浏览器侧，被复制的 Cookie 在过期前仍然有效。M1 引入 `session` 表或把 `user.session_epoch` 写进 Cookie 并校验，登出时自增。
2. **`/metrics` 与结构化指标**：解析队列深度、检索 p95、拒答率。
3. **OpenAPI → TS 类型**：加 `openapi-typescript` 生成 `src/api/schema.d.ts`，CI 里 diff 不一致就失败。
4. **fixture**：3-5 份脱敏 PDF 与逐字段黄金输出。

做完这一周，项目从"只有文档"变成"能登录、能建成员、能跑测试、能一键起栈"，后面每个里程碑都在这条骨架上加肉。
