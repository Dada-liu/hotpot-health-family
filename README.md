# hotpot 健康家

**把家人的健康，留在自己家里。**

一套本地优先、引用可回溯的家庭健康档案：把体检报告、门诊/住院病历、化验单、影像报告、费用清单和发票收进一处，能查指标、能看趋势、能问问题，每个答案都能回到原报告的那一页。

[官网](https://dada-liu.github.io/hotpot-health-family/) · [品牌手册](brand/README.md) · [商业物料](marketing/README.md) · [产品文档](docs/01-requirements.md) · [GitHub](https://github.com/Dada-liu/hotpot-health-family)

> 给 Agent 的部署入口：先读 [website/agent-deploy.md](website/agent-deploy.md)，按文档完成本地部署、健康检查和交付说明。

![hotpot 健康家产品主视觉](brand/assets/og-image.png)

## 为什么做

一个普通家庭每年产生几十份医疗文档：体检报告、门诊病历、化验单、影像报告、费用清单。它们散在手机相册、微信收藏、医院小程序和纸质文件袋里。

真正的问题不是“没有报告”，而是：

- **找不到**：复诊前翻半小时相册，医生问的那一项偏偏没有。
- **读不懂**：化验单是表格，不是文章；通用 AI 总结得很顺，却不知道有没有编。
- **不敢传**：父母的报告属于敏感个人信息，不想为了一个工具把全家数据交给云端。

hotpot 健康家把这三件事拆开解决：收进来、结构化、问得出、追得回。产品解释文档，不做诊断、不开处方、不替代医生。

## 现在能做什么

| 能力 | 说明 |
| --- | --- |
| 报告导入 | PDF、扫描件、手机图片（JPG/PNG/WebP/BMP/TIFF/HEIC），单份 25MB |
| OCR 与结构化 | 文本层直抽或 OCR；化验指标逐项确认后入库，失败标记而不是编造 |
| 指标与趋势 | 最新指标、跨年份趋势、参考范围；参考范围来自原报告，缺失就说明缺失 |
| 带引用问答 | 数值问题走 SQL，叙述问题走混合检索 + 重排；每个事实句带 [S1]/[S2]，点回原文页码与高亮 |
| 多轮追问 | 同一会话接得住“那它的参考范围呢”；切成员自动换会话 |
| 家庭权限 | owner / member / viewer；成年成员默认看不到彼此明细；敏感操作需确认并留审计 |
| 提醒 | 用药、复诊、检查；规则在数据库，重启不丢、不重复打扰 |
| 设置 | owner 配置嵌入/重排/生成/OCR 模型与检索参数；公网端点默认关闭 |
| 本地优先 | 默认只监听 `127.0.0.1`，不登录云账号，不做遥测 |

暂不支持：费用对账、保险理赔结论、医生端诊断、医院 HIS 集成、Web Push 与静默时段、跨设备自动同步。

## 10 分钟开始

### Docker Compose（推荐）

```bash
git clone https://github.com/Dada-liu/hotpot-health-family.git
cd hotpot-health-family
cp .env.example .env
# 编辑 .env，填入 FHK_SECRET_KEY：openssl rand -hex 32
docker compose up -d
open http://127.0.0.1:5173
```

首次进入初始化页：建家庭、建 owner 账号。API 文档在 `http://127.0.0.1:8000/api/docs`，健康检查在 `http://127.0.0.1:8000/healthz`。

### 本地开发

```bash
make venv
make db-up && make migrate
make dev
cd frontend && npm install && npm run dev
```

可选：补齐“本人、妻子、女儿、父亲、母亲”五位 demo 成员（幂等，不删除已有成员）：

```bash
make seed-demo
```

端口：web `5173`、api `8000`、postgres `55432`，全部绑定 `127.0.0.1`。

### 最小闭环

导入两份不同日期的体检 PDF → 成员页看到指标趋势 → 问“肌酐是多少” → 追问“那它的参考范围呢” → 设一条复诊提醒，到点从铃铛里处理。

## 产品边界（硬约束）

- 不诊断、不开处方、不调整剂量、不排除急症。
- 遇到诊断结论、用药/剂量变更、急症症状、超出本家庭的他人数据、法律/保险结论，固定拒答并引导就医。
- 没有原文参考范围，不把指标说成“正常/异常”。
- 每个来自文档的事实句必须带引用；证据不足就明确说“资料里没有”。
- 不编造医院、医生、日期、金额或药名。

## 架构

```
Vue 3 + Vite  →  FastAPI  →  PostgreSQL + pgvector
                      ├─ ingest：解析 / OCR / 结构化 / 索引（请求内同步）
                      ├─ retrieve：SQL + 稠密/字面检索 + 重排
                      ├─ qa：规则路由 / 生成 / 引用校验
                      └─ schedule：提醒展开与 sweep（读写请求触发）
```

worker、LangGraph 与 SSE 已启用（`FHK_JOB_MODE` 控制上传是否异步）；六阶段流水线仍是目标设计。目标与实装的逐条对照见 [docs/03-architecture.md](docs/03-architecture.md) 第 11 节。

核心决策与代价见 [docs/03-architecture.md](docs/03-architecture.md)；数据模型与 API 见 [docs/06-data-model-and-api.md](docs/06-data-model-and-api.md)；检索、引用与拒答见 [docs/05-retrieval-and-qa.md](docs/05-retrieval-and-qa.md)。

## 项目状态

**M0–M6 已交付**：前端骨架与初始化、成员档案与权限、PDF/图片导入与 OCR、指标结构化与趋势、带引用问答与多轮、提醒、owner 设置模型与检索参数；M5 收紧了参考区间、拒答、审计与未确认引用；M6 增加异步 job/worker、LangGraph 编排、SSE 流式问答与 Recall/MRR 评测门禁。

已知限制：

- 扫描件 OCR 质量依赖图片清晰度；复杂表格可能需要人工校正。
- 部分医院 PDF 是图片型，必须走 OCR。
- 目前以单家庭、本地部署为主；多家庭/机构版另议。
- 本地开发需要 Node 20+、Python 3.12、Docker；Windows 建议用 Docker Compose。

测试与验收见 [docs/10-implementation.md](docs/10-implementation.md)；Recall/MRR 评测门禁与合成语料基线见 [docs/08-evaluation.md](docs/08-evaluation.md)。

## 文档地图

| 文档 | 回答什么问题 |
| --- | --- |
| [docs/01-requirements.md](docs/01-requirements.md) | 给谁用、解决什么、功能边界、验收标准 |
| [docs/02-community-research.md](docs/02-community-research.md) | 社区/开源怎么做，采纳什么、拒绝什么 |
| [docs/03-architecture.md](docs/03-architecture.md) | 系统由哪些部分组成，关键决策与代价 |
| [docs/04-document-pipeline.md](docs/04-document-pipeline.md) | 一份报告从上传到可检索、可结构化，经过哪些步骤 |
| [docs/05-retrieval-and-qa.md](docs/05-retrieval-and-qa.md) | 提问后怎么检索、怎么编排、怎么引用、什么时候拒答 |
| [docs/06-data-model-and-api.md](docs/06-data-model-and-api.md) | 表结构、索引参数、API 契约 |
| [docs/07-scheduling.md](docs/07-scheduling.md) | 吃药/复查提醒怎么存、怎么触发、怎么不重复打扰 |
| [docs/08-evaluation.md](docs/08-evaluation.md) | 50 条评测集怎么造、指标怎么算、门禁多少 |
| [docs/09-security-privacy.md](docs/09-security-privacy.md) | 医疗健康数据的合规、加密、权限、删除 |
| [docs/10-implementation.md](docs/10-implementation.md) | 目录结构、里程碑、测试、部署、风险 |
| [docs/11-frontend-guidelines.md](docs/11-frontend-guidelines.md) | 界面准则：布局、token、组件、交互、无障碍验收 |

阅读顺序：01 → 02 → 03 → 05 → 06，其余按需。原始需求在 [PRD.md](PRD.md)，只读，作为范围依据。

## 品牌与商业化

- 品牌名：**hotpot 健康家**；`hotpot` 小写，与中文之间留空格。
- 主标语：**把家人的健康，留在自己家里。**
- 品牌资产：`brand/assets/`；使用规则见 [brand/README.md](brand/README.md)。
- 官网源码：`website/`；GitHub Pages 自动部署。
- 商业物料：一页纸、路演 deck、定价、GTM、销售话术、发布文案，见 [marketing/README.md](marketing/README.md)。

## 许可证与商业授权

代码采用 [AGPL-3.0](LICENSE)。个人与家庭可免费自部署；机构内部使用也需遵守 AGPL。需要白标、闭源集成、免 AGPL 义务的机构授权，请通过 GitHub Issues 或 hhdaxia@qq.com 联系。

## 参与贡献

- 先读 [AGENTS.md](AGENTS.md) 与目标目录的 `README.md` / `AGENTS.md`。
- 每个目录保持 `README.md` + `AGENTS.md` + `AGENTS_zh-CN.md` 三份文档同步。
- 报告解析改动需要 fixture 与 golden 结构化输出测试；检索改动需要跑 `make eval --gate` 并与 `eval/baseline/m6.json` 比较。
- 不使用真实家庭数据做演示或测试；所有示例必须脱敏或合成。
