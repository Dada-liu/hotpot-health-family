# docs/

本目录是 **hotpot 健康家**（本地优先、引用可回溯的家庭健康档案）的**契约层**：产品范围、技术决策、数据结构、接口形状、界面规则、验收口径。所有后续实现以这里为准。

## 文档

| 文件 | 内容 | 稳定性 |
| --- | --- | --- |
| [01-requirements.md](01-requirements.md) | 产品需求：角色、场景、FR-01..FR-20、NFR、版本范围、验收清单 | 会随产品迭代 |
| [02-community-research.md](02-community-research.md) | 社区方案调研、对比结论、采纳/拒绝矩阵 | 归档，追加不改写 |
| [03-architecture.md](03-architecture.md) | 架构原则、ADR、系统上下文、模块、部署、容量预算、失败模式 | 契约 |
| [04-document-pipeline.md](04-document-pipeline.md) | 文档状态机、解析、结构化抽取、分块、质量门 | 契约 |
| [05-retrieval-and-qa.md](05-retrieval-and-qa.md) | 意图分流、混合检索、重排、LangGraph 图、引用协议、拒答 | 契约 |
| [06-data-model-and-api.md](06-data-model-and-api.md) | ER 图、DDL 要点、索引参数、REST/SSE 契约、错误码 | 契约 |
| [07-scheduling.md](07-scheduling.md) | 提醒模型、RRULE 展开、轮询认领、幂等、agent 建议提醒 | 契约 |
| [08-evaluation.md](08-evaluation.md) | 50 条评测集、指标定义、门禁阈值；v1 只有烟测，指标门禁未启用 | 契约 + 现状登记 |
| [09-security-privacy.md](09-security-privacy.md) | 数据分级、PIPL 对应动作、权限、加密、审计、威胁模型 | 契约 |
| [10-implementation.md](10-implementation.md) | 目录结构、依赖、里程碑、测试策略、CI、部署、风险 | 计划 |
| [11-frontend-guidelines.md](11-frontend-guidelines.md) | 用户画像、同类产品调研、布局、token、组件、页面模式、交互、无障碍验收 | 契约 |

说明：03–09 各篇末尾都有「实装差异与决策」表。正文写目标形态；当前代码做到哪一步、哪些还是目标，以那张表为准，不要只看正文引用里的 LangGraph、SSE、worker 等目标词。

## 产品与推广文档

| 目录 | 内容 |
| --- | --- |
| [brand/](../brand/README.md) | 品牌定位、命名、Logo、配色、语气与使用规则 |
| [marketing/](../marketing/README.md) | 一页纸、路演 deck、定价、GTM、销售话术、发布文案、指标 |
| [website/](../website/README.md) | 官网源码、响应式验收、GitHub Pages 部署 |

对外文案以品牌手册与定价文档为准；官网、物料、README 不各写一套品牌口径。

## 阅读顺序

- 想了解"做什么"：01。
- 想知道"为什么这么选"：02 → 03。
- 要动手写代码：03 → 06 → 04/05/07 → 10。
- 要动前端：11 → 01（场景）→ 05（引用与拒答的语义）。
- 要判断"改坏了没有"：08。

## 约定

1. 契约文档（03..09）修改时必须写清"改了什么、影响哪些已实现部分、是否需要迁移"。
2. 涉及表结构、接口、阈值的改动，先改这里，再改代码，最后补测试。
3. 调研文档只追加，不重写历史结论；结论变化用"更新记录"小节说明。
4. 所有外部结论都附来源链接，便于复核。
