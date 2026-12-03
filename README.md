# 家庭健康知识库（family-health-management）

把一家人散落在相册、文件袋、医院小程序里的**体检报告、门诊 / 住院病历、检查报告、费用清单、发票**，收进一个可检索、可问答、可回溯原文的家庭档案。

产品的核心不是 "聊天"，而是**证据**：每个结论都要能点回原件的那一页、那一行。



* 输入依据：[PRD.md](PRD.md)（不改写，作为唯一原始需求）

* 当前状态：**M4 已交付**——在 M3 模型版之上新增「设置」页：owner 按家庭配置嵌入 / 重排 / 生成 / OCR 与检索参数，保存即生效无需重启；嵌入模型更换后旧向量自动隔离并可一键重建索引；公网模型端点默认禁用。契约见 [docs/06-data-model-and-api.md](docs/06-data-model-and-api.md) 第 2.7、4.2.3 节，交付与验收见 [docs/10-implementation.md](docs/10-implementation.md) 第 4 节 M4 段。M3 的降级矩阵与延迟实测见 [docs/05-retrieval-and-qa.md](docs/05-retrieval-and-qa.md)。

* 技术栈（PRD 指定）：Python + Vue + PostgreSQL/pgvector + bge-m3 + bge-reranker + LangGraph + 引用溯源 + 50 条自建 QA 评测集。

## 文档地图



| 文档                                                             | 回答什么问题                    |
| -------------------------------------------------------------- | ------------------------- |
| [docs/01-requirements.md](docs/01-requirements.md)             | 给谁用、解决什么、功能边界、验收标准        |
| [docs/02-community-research.md](docs/02-community-research.md) | 社区 / 开源怎么做，我们采纳什么、拒绝什么    |
| [docs/03-architecture.md](docs/03-architecture.md)             | 系统由哪些部分组成，关键决策与代价         |
| [docs/04-document-pipeline.md](docs/04-document-pipeline.md)   | 一份报告从上传到可检索、可结构化，经过哪些步骤   |
| [docs/05-retrieval-and-qa.md](docs/05-retrieval-and-qa.md)     | 提问后怎么检索、怎么编排、怎么引用、什么时候拒答  |
| [docs/06-data-model-and-api.md](docs/06-data-model-and-api.md) | 表结构、索引参数、API 契约           |
| [docs/07-scheduling.md](docs/07-scheduling.md)                 | 吃药 / 复查提醒怎么存、怎么触发、怎么不重复打扰 |
| [docs/08-evaluation.md](docs/08-evaluation.md)                 | 50 条评测集怎么造、指标怎么算、门禁多少     |
| [docs/09-security-privacy.md](docs/09-security-privacy.md)     | 医疗健康数据的合规、加密、权限、删除        |
| [docs/10-implementation.md](docs/10-implementation.md)         | 目录结构、里程碑、测试、部署、风险         |
| [docs/11-frontend-guidelines.md](docs/11-frontend-guidelines.md) | 界面准则：布局、token、组件、交互、无障碍验收 |

阅读顺序建议：01 → 02 → 03 → 05 → 06，其余按需。

按交付类型分：**产品文档** = 01 + 02；**架构文档** = 03 + 04 + 05 + 06 + 07 + 08 + 09；**界面准则** = 11；**实施文档** = 10。

## 五个已定的核心决策



1. **本地优先、单家庭部署**：数据不出机器，默认只监听 `127.0.0.1`。医疗健康属于敏感个人信息，云端多租户不是 v1 的题。

2. **双轨索引**：纯文本 chunk 负责 "读懂叙述"，结构化指标行（`lab_result`）负责 "查得准"。只做向量检索回答不了 "我爸肌酐三年趋势"。

3. **查询分流**：事实类问题走 SQL 聚合，叙述类问题走混合检索 + 重排，越界问题直接拒答。三者由 LangGraph 路由，不共用一条链路。

4. **引用是产物，不是装饰**：chunk 自带 `doc_id/page/bbox/字符偏移`，模型只许引用给定句柄，服务端校验句柄真实存在且被检索到。

5. **提醒的真相在数据库里**：RRULE 规则 + 物化 occurrence 表 + 轮询认领，不依赖进程内定时器，重启不丢、不重复。

## 目录约定（PRD 第 3 条）

每个目录都带 `README.md`（这一层干什么）与 `AGENTS.md`（改这一层怎么做）。父层只概述直接子目录，细节沉在子目录里。Markdown 是代码：契约、决策、验收先写进 `docs/`，再写代码。

所有有代码的目录都带齐三份文档：`backend/`、`backend/app/`、`backend/app/api/`、`backend/app/core/`、`backend/app/store/`、`backend/app/ingest/`、`backend/app/retrieve/`、`backend/app/qa/`、`backend/app/models/`、`backend/app/settings/`、`backend/eval/`、`backend/tests/`、`frontend/`、`infra/`、`eval/`、`models/`、`scripts/`。M3 要建的包（`worker`、模型客户端）在目录出现时同步补文档，不提前建空目录。

## 快速开始

```bash
cp .env.example .env                       # 然后填 FHK_SECRET_KEY：openssl rand -hex 32
docker compose build                       # 首次构建 api 与 web 镜像
make up                                    # db + api + web
open http://127.0.0.1:5173                 # 首次进入初始化页：建家庭 + owner 账号
# API 文档 http://127.0.0.1:8000/api/docs   健康检查 http://127.0.0.1:8000/healthz
```

本地开发（不用容器跑 API/前端）：

```bash
make db-up && make migrate                 # 只起数据库并建表
make dev                                   # uvicorn :8000，热重载
make rerank                                # 可选：重排服务 :8082（不起则问答自动降级）
cd frontend && npm install && npm run dev  # vite :5173，/api 代理到 8000
make test                                  # 146 个用例（集成测试需要 db-up；模型用例在 Ollama/rapidocr 不可用时自动跳过）
```

端口：web 5173、api 8000、postgres 55432（都绑 `127.0.0.1`）。`make up` 后 api 容器自己跑 `alembic upgrade head`，不用手工迁移。

M3 能做的：建家庭、登录 / 登出、成员 CRUD（软删除需输入姓名确认）、按角色隔离；导入 PDF（同步解析、sha256 去重），文本层直抽或扫描件 OCR 后自动抽指标并标「待确认」、逐项校正或一键确认；问数值（确定性 SQL + 行级引用）、问叙述（向量检索 + 重排 + LLM 生成，每事实句带 [Sx]，点引用回原文那一页并高亮）；急症、诊断、用药、法律、第三方五类问题直接拒答；改写问法（如"血脂高不高"）不再依赖字面同义词；按成员看最新指标、趋势与文档时间线；设用药 / 复诊 / 检查提醒，到点进顶部铃铛，可完成 / 顺延 / 跳过；同一会话里能接「那它的参考范围呢」这类指代，切成员自动换会话。模型全部可降级：Ollama 或重排服务不在线时返回字面召回 / 模板答案并在 note 里说明，不 500。暂不支持：费用对账、agent 建议、Web Push 与静默时段、导出。

最小可用闭环（M2）：导入两份不同日期的体检 PDF → 成员页看到指标趋势 → 提问 "肌酐是多少" → 追问 "那它的参考范围呢" → 设一条复诊提醒，到点从铃铛里处理。