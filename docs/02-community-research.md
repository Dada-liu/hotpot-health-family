# 社区方案调研

状态：v0.1（2026-11-29）

用途：为 [03-architecture.md](03-architecture.md) 的 ADR 提供依据；只记录 "别人怎么做、我们采纳哪一条、为什么"。

约定：本文只追加，不重写历史结论；结论被推翻时在末尾 "更新记录" 里写明。

## 1. 方法与范围

调研围绕 PRD 指定的技术栈（pgvector、bge-m3、bge-reranker、LangGraph、引用溯源、自建评测集）展开，覆盖 7 个问题：



1. 端到端开源 RAG 平台把 "解析 — 分块 — 检索 — 引用" 做到了什么程度，值不值得直接用。

2. 全在 PostgreSQL 里做向量 + 关键词混合检索，可行性、代价、版本前提。

3. 中文全文检索在 PG 里的可选方案。

4. bge 系列模型的规格、部署成本、三路向量（dense/sparse/colbert）该用几路。

5. 体检 / 化验单这类**表格型**文档怎么解析、怎么分块、怎么保证引用能定位。

6. 编排层用什么形态（链 vs 图），以及引用如何做到 "可核验" 而不是 "看起来有来源"。

7. 同类产品已经验证了哪些交互（待确认、趋势、就诊材料），以及医疗场景的安全红线。

## 2. 结论先行



| #  | 结论                                                                                                                  | 影响到   |
| -- | ------------------------------------------------------------------------------------------------------------------- | ----- |
| C1 | 不自建 RAG 平台，但**照搬它的三条工程经验**：深度解析优先、模板化分块、混合检索后重排                                                                     | 04、05 |
| C2 | pgvector 0.8 的 `iterative_scan` 是**带成员过滤**的必选项，否则高选择性过滤下 HNSW 会返回不足 k 条                                             | 05、06 |
| C3 | v1 用 `sparsevec`（bge-m3 稀疏向量）+ `tsvector`（pg\_jieba）做关键词通道，不引入 ParadeDB：单家庭 20 万 chunk 的规模用不上 BM25 引擎，还多背一个 AGPL 扩展 | 03、06 |
| C4 | bge-m3 只用 dense + sparse 两路；colbert 多向量不落库（存储与延迟不划算），需要时用重排补精度                                                      | 05    |
| C5 | 表格文档的关键不是 "更好的分块"，而是**先把行抽成结构化记录**；纯文本 chunk 只承载叙述与结论                                                               | 04    |
| C6 | LangGraph 用 "有界自我修正" 图：路由 → 检索 → 判分 → 重写（≤2 次）→ 生成 → 引用校验；checkpoint 落 Postgres                                     | 05    |
| C7 | 引用要**服务端校验**：句柄存在 + 引用片段与陈述相关；只让模型 "标个号" 必然出现真实文件名 + 错误结论                                                           | 05、08 |
| C8 | 提醒用 "规则表 + 物化 occurrence + 轮询认领"，不用进程内定时器、不引入 Celery；RRULE 必须带 TZID                                                 | 07    |

## 3. 分领域调研

### 3.1 端到端开源 RAG 平台

代表：RAGFlow、Dify、FastGPT、QAnything、AnythingLLM。

RAGFlow 的定位最贴近本项目：核心主张是 "深度文档理解优先"，用 DeepDoc 做版面分析、OCR、表格结构识别，再按模板分块，检索侧 BM25 + 向量并行 + RRF 融合 + 重排，答案带可点击的原文快照。它把解析质量当成 RAG 效果的上限，明确反对 "固定长度切块把表格切断"。

值得注意的演进：0.21 起引入 Ingestion Pipeline 与 Long-Context RAG（用 LLM 给 chunk 补章节信息，缓解碎片化），说明纯 chunk 检索在长文档上确有天花板，但作者也强调 "不能放弃索引去用 grep"。

不直接采用的原因：



* 平台自带一套文档管理、租户、模型编排 UI，我们要的是嵌进自己产品的一个模块，改造成本高于重写。

* 它的存储层抽象支持多种向量库，而本项目锁定 PG，借它的设计思想比借它的代码划算。

* 许可与依赖面（Docker 多容器、Elasticsearch/Infinity 可选）对单机家庭部署过重。

**采纳**：解析优先、模板 / 结构感知分块、混合检索 + 重排 + 引用快照的产品形态。

来源：[RAGFlow 0.21 发布说明](https://www.ragflow.io/blog/ragflow-0.21.0-ingestion-pipeline-long-context-rag-and-admin-cli)、[DataCamp：RAGFlow 解读](https://www.datacamp.com/zh/tutorial/ragflow)

### 3.2 PostgreSQL 内的向量与混合检索

三条事实决定了选型：



1. **过滤与 ANN 的矛盾**。HNSW 先扫索引再应用 `WHERE`。官方文档写明：若条件只匹配 10% 的行、`ef_search=40`，平均只能返回 4 条；匹配 0.1% 时可能一条都没有 —— 查询不报错，只是悄悄返回太少。对一个家庭做 `member_id` 过滤，选择性恰好很高。

2. **0.8.0 的解法**是 `hnsw.iterative_scan`（`strict_order` / `relaxed_order`）与 `hnsw.max_scan_tuples`（默认上限 20000）：首轮不够就继续扫，直到凑够或到阈值；同时改进了代价估算，必要时改走 B-tree 拿 100% 召回。

3. **BM25 不是 PG 原生能力**。原生 `tsvector + ts_rank` 是词频排序，不是 BM25。要真 BM25 得装 ParadeDB 的 `pg_search`（Tantivy，AGPL-3.0）或 `pg_textsearch`（需 `shared_preload_libraries`，托管环境常不可用）。

规模测算：单家庭 ≤ 200k chunk，`sparsevec` 暴力内积（每查询 20 万次点积）在单机上仍是毫秒级到几十毫秒级，没有建 ANN 索引的必要；因此关键词通道不需要 BM25 引擎。

**决策**：pgvector 0.8 + HNSW（dense）+ `sparsevec`（稀疏）+ `tsvector/pg_jieba`（字面兜底）+ RRF 融合。ParadeDB 列入 "召回不足时的升级项"，需 ADR。

来源：[pgvector 0.8.0 发布公告](https://www.postgresql.org/about/news/pgvector-080-released-2952/)、[pgvector 0.8 文档（过滤与迭代扫描）](https://access.crunchydata.com/documentation/pgvector/0.8.0/pdf/pgvector.pdf)、[过滤场景实测说明](https://www.steezr.com/en/blog/pgvector-08-vs-dedicated-vector-db-when-postgres-is-enough)、[ParadeDB：PG 里的混合检索](https://www.paradedb.com/blog/hybrid-search-in-postgresql-the-missing-manual)

### 3.3 中文分词

PG 默认 parser 按空格标点切，中文不可用。两个主流扩展：



| 方案        | 基础    | 特点                      | 运维坑                 |
| --------- | ----- | ----------------------- | ------------------- |
| zhparser  | SCWS  | 支持自定义词典、配置丰富            | 词典更新后需重建连接，等于清空连接池  |
| pg\_jieba | jieba | `jiebacfg`（Mix）兼顾准确率与新词 | 新连接自动装载新词典，旧连接随回收替换 |

一个生产案例的结论值得记：标签类词典会持续增长，词典更新是常态而非一次性动作，因此选了 `pg_jieba`。本项目没有 "标签" 但会有大量**药名、检查项目名、医院名**（未登录词），同样受益于 Mix 策略与热更新。

**决策**：`pg_jieba`，配置 `jiebacfg`；自定义词典维护在仓库 `infra/postgres/dict/` 并在迁移里加载。

来源：[阿里云 PolarDB 全文检索文档](https://help.aliyun.com/zh/polardb/polardb-for-postgresql/full-text-search-introduction/)、[pg\_jieba 选型与连接池经验](https://developer.aliyun.com/article/1780620)、[腾讯云 pg\_jieba 分词策略](https://cloud.tencent.com.cn/document/product/409/138227)

### 3.4 嵌入与重排

bge-m3（568M，1024 维，8192 token，100+ 语言）一次前向同时产出 dense、sparse（词权重）、colbert（多向量）三种表示，是 "中文 + 混合检索" 的默认选择。



* **dense**：语义召回主力。

* **sparse**：专有名词、指标缩写、药名的精确匹配，正好补 dense 的短板（"TSH" vs "促甲状腺激素"）。

* **colbert**：多向量存储量按 token 数膨胀，10 倍级存储换边际收益；单家庭场景不划算，用 cross-encoder 重排替代。

bge-reranker-v2-m3：568M，权重约 2.27GB，8k 上下文。CPU 可跑，但成本与候选数成正比（20-50 个候选可行，上百个高并发不行）；有 GPU 时优先 GPU。

**决策**：dense + sparse 入库，colbert 不用；重排 top-30，输出 top-8（可配 6-12）。

来源：[BGE M3 官方说明](https://bge-model.com/tutorial/1_Embedding/1.2.1.html)、[BGE Reranker v2 规格](https://bge-model.com/bge/bge_reranker_v2.html)、[CPU 部署与重排成本边界](https://blog.lo0.es/posts/rag-en-cpu-plano-datos-generacion/)

### 3.5 文档解析（本项目最脏的一段）

体检报告、化验单、出院小结的共同点：**版面即语义**。指标是一张多列表格，参考区间在列里，异常箭头在数值后，跨页续表很常见。



| 方案                      | 形态                       | 强项                                  | 弱项                    |
| ----------------------- | ------------------------ | ----------------------------------- | --------------------- |
| PaddleOCR-VL            | 版面分析 + 0.9B VLM 两阶段      | 109 语言，表格 / 公式 / 图表，资源占用低，公开基准 SOTA | 部署需要模型服务；复杂合并单元格仍需后处理 |
| MinerU 2.5              | 1.2B，两阶段（版面 + 识别）        | 学术 / 多栏 / 公式强，表格（含无框、旋转、长表）改进明显     | 偏文档版式，票据类不是主战场        |
| 商业 API（TextIn xParse 等） | SaaS                     | 合并单元格、嵌套子表、跨页长表最稳                   | 数据出域、按量付费，与 "本地优先" 冲突 |
| 传统 OCR + 规则             | Tesseract/PaddleOCR 检测识别 | 便宜、可控                               | 表格结构基本靠猜              |

RAGFlow 已把 PaddleOCR 作为可选远端解析器接入，说明 "解析器可插拔" 是社区共识而不是特例。

**决策**：



1. 解析器做成接口（`Parser`），v1 实现两条：`pdf_text`（有文本层直接抽，最快最准）与 `paddleocr_vl`（扫描件 / 图片）。MinerU 作为可插拔备选，只用于论文式长文档。

2. 表格不指望一次解析就完美：解析产物是 `blocks`（含 `table` 类型和单元格坐标），再走**结构化抽取 + 置信度 + 人工确认**，把不可避免的错误显性化。

3. 商业 API 只在用户显式开启 "允许外部解析" 时可用，默认关闭。

来源：[PaddleOCR-VL 模型说明](https://www.paddleocr.ai/latest/version3.x/algorithm/PaddleOCR-VL/PaddleOCR-VL.html)、[PaddleOCR-VL 两阶段流程](https://www.paddleocr.ai/latest/version3.x/pipeline_usage/PaddleOCR-VL.html)、[MinerU 2.5 说明](https://pypi.org/project/mineru/2.5.1/)、[复杂表格解析横评](https://juejin.cn/post/7654480264186888226)

### 3.6 分块

社区经验比较一致：



* 纯散文 500-1500 字符、10-20% 重叠；框架默认值（4000 字符）普遍偏大。

* 结构化文档先按标题切，chunk 带上标题路径作为前缀。

* 表格尽量整表保留；必须切时按行组切，每段重复表头。

* 父子块（small-to-big /parent-child）：用小块检索保证精度，命中后回取父块给模型保证上下文。HRR 那类分层检索论文也报告了 Hit Rate 与 MRR 的提升。

**决策**：child 240-360 字（表格按 "表头 + 5-15 行" 为一组），parent = 报告的一个小节或一张表（≤1800 字），检索命中 child、生成用 parent；标题路径写进 child 前缀。

来源：[按语料形态选分块](https://tpiros.dev/ai-engineering-for-web-developers/rag-that-actually-works/)、[父子块检索原理](https://ai-tldr.dev/learn/rag/advanced-rag/parent-document-retrieval/)、[HRR：分层分块 + 重排](https://arxiv.org/pdf/2503.02401)

### 3.7 编排

LangGraph 的价值不在 "能画图"，而在三件事：



1. **条件边**：检索结果不行就重写再查，而不是硬着头皮生成。LangChain 官方的 self-reflective RAG 示范了 CRAG/Self-RAG 两种循环。

2. **有界**：社区实现普遍设 `MAX_RETRIES = 2`，图必须有终止条件，否则一次坏查询能烧掉整晚的 token。

3. **可恢复**：`PostgresSaver` 以 `thread_id` 存状态，进程重启后多轮对话不丢；生产环境用它替换 `InMemorySaver` 是标准做法。

**决策**：`StateGraph` + `PostgresSaver`，节点全部可观测（每节点记 span）；重试上限 2；任何节点异常都收敛到 "降级回答" 而不是 500。

来源：[LangChain：Self-Reflective RAG with LangGraph](https://blog.langchain.com/agentic-rag-with-langgraph/)、[Corrective RAG 图结构](https://www.masterclassbuddy.com/workflows/lg-corrective-rag)、[生产实践：PostgresSaver 与可观测性](https://www.ephizen.com/blog/langgraph-rag-with-langfuse-part-1)

### 3.8 引用溯源

社区把这件事故意拆成四步，缺一步就会 "看起来很可信但实际错"：



1. **索引期**：每个 chunk 带稳定 ID + 文件名 + 页码 + 空间位置（bbox）；正文里插入轻量锚点，空间元数据单独存，避免污染文本。

2. **生成期**：上下文打包时给每段一个短句柄（S1、S2），模型只允许引用句柄。

3. **校验期**：把引用的原文片段在 chunk 里做精确 / 模糊匹配得到 span，再用 NLI 或 LLM judge 判断 "这段原文是否支持这句话"；不支持的引用丢弃或标红。

4. **渲染期**：展示引用片段在原文中的高亮位置、文档版本与深链，而不只是脚注编号。

还有一条常被忽略的：**文档更新 / 重切后旧引用要能失效**。所以引用必须指向 `chunk_version`，而不是 "第 3 段" 这种位置描述。

**决策**：句柄 + 服务端存在性校验（M1）→ span 匹配（M2）→ NLI 判蕴（M3）；评测里同时算引用精确率与引用召回率。

来源：[可核验引用七步法](https://iotdigitaltwinplm.com/how-to-add-verifiable-citations-to-rag-answers-attribution-span-level-grounding-and-citation-evals-2026/)、[为 chunk 建立引用锚点](https://www.tensorlake.ai/blog/rag-citations)、[为什么 "模型自己标来源" 不够](https://www.algomooc.com/llm/questions/project-rag-rag-citation-attribution)

### 3.9 同类产品



| 产品     | 已做的                                                                     | 对我们的意义                           |
| ------ | ----------------------------------------------------------------------- | -------------------------------- |
| 银杏健康   | 家庭多成员独立档案、拍体检报告自动整理指标、异常项对照往年、把问题标到身体部位、自动提取先进 "待确认" 再入档、可邀请他人只读或共同维护   | 验证了 "待确认" 这一交互是刚需；也验证了家庭共享需要分级权限 |
| 康盾     | 成员档案切换、多页合并识别、字段抽取（医院 / 科室 / 日期 / 诊断 / 异常指标 / 用药）、指标趋势搜索、一键生成就诊材料导出 PDF | 验证了 "就诊材料导出" 是高价值输出，可作为 M3 的差异化  |
| 华为运动健康 | 体征与运动数据、健康计划、提醒                                                         | 它管 "日常体征"，不管 "医院文档"，两者是互补而非竞争    |
| 丁香医生   | 在线问诊、处方、购药                                                              | 它管 "一次咨询"，不管 "长期档案"；我们的问答明确不做问诊  |

产品层的共同结论：**用户要的不是聊天，是 "我爸妈的资料我能找到、能看懂、能带去给医生"**。所以首页应该是 "待确认 + 近期提醒 + 最近导入"，而不是一个空白输入框。

来源：[银杏健康（App Store 说明）](https://apps.apple.com/cn/app/%E9%93%B6%E6%9D%8F%E5%81%A5%E5%BA%B7-ai%E5%8C%BB%E7%96%97%E5%8A%A9%E6%89%8B/id6778361563?platform=tv)、[康盾（App Store 说明）](https://apps.apple.com/us/app/%E5%BA%B7%E7%9B%BE/id6748974173)、[华为运动健康](https://consumer.huawei.com/en/mobileservices/health/)

### 3.10 医疗安全边界

三类公开信息指向同一个设计：



* 专业医疗 AI 的定位是 "健康问答、报告解读、就医引导"，遇到用药调整、剂量变更、停药决策时**拒绝给方案并把用户推向能承担责任的人**。

* 医生 "AI 分身" 产品明确设置拒答机制：涉及治疗决策或用药风险直接拒答并引导线下就医；同时对服务记录做常态化分析。

* 监管与法律评论反复强调："仅供参考" 不是万能免责，平台对医疗健康这类高风险内容负有更高的注意义务与风险告知义务。

对本项目的含义：不能把 "拒答" 做成兜底文案，而要**在问题进入检索之前就分类**，并且拒答话术要给出可执行的下一步（带哪份材料、挂什么科、什么情况打 120）。

来源：[专业医疗 AI 的边界（产品分析）](https://www.woshipm.com/ai/6498836.html)、[AI 分身的拒答机制（央视网）](http://jiankang.cctv.com/2026/06/01/ARTIizhHAXvGnqjNyxzdGRYP260529.shtml)、[AI 问诊荐药的风险与责任（人民网）](http://sh.people.com.cn/n2/2026/0929/c176737-41711100.html)

### 3.11 调度



| 方案              | 事实源              | 优点                           | 问题                                  |
| --------------- | ---------------- | ---------------------------- | ----------------------------------- |
| 进程内 APScheduler | 进程内存或 jobstore   | 轻，cron/interval/date 三种触发器   | 库本身不是守护进程；多实例会重复执行；重启期间的 job 需要补跑策略 |
| Celery beat     | broker + beat 进程 | 生态成熟、重试与并发                   | 必须且只能有一个 beat，仍需 broker；单机家庭场景过重    |
| 数据库轮询           | 表                | 重启不丢、天然幂等、多实例用 `SKIP LOCKED` | 有轮询延迟（秒级），需要自己写重试                   |

**决策**：数据库为唯一事实源。`reminder`（规则）+ `occurrence`（物化未来 60 天）+ `delivery`（投递记录）。worker 每 30s 用 `FOR UPDATE SKIP LOCKED` 认领到期项。

RRULE 用 RFC 5545 语义，**必须带 TZID**，否则跨时区 / 夏令时会漂移；例外用 `EXDATE`，单次改期用 `RECURRENCE-ID`。

来源：[APScheduler 说明](https://pypi.org/project/APScheduler/)、[Celery beat 单实例约束](https://docs.celeryq.dev/en/v5.3.5/userguide/periodic-tasks.html)、[调度器选型对比](https://www.geo-dashboard.com/data-refresh-automation-pipelines/scheduler-selection-celery-apscheduler-cron/)、[RFC 5545](https://datatracker.ietf.org/doc/rfc5545/)、[RRULE 不带 TZID 的漂移问题](https://www.npmjs.com/package/@dateline/recurring)

### 3.12 评测



* 20-50 条高质量查询的固定回归集，足以在 CI 里拦住大多数退化；更大规模用于周期性基准。

* 检索与生成分开评：检索看 Recall@k / MRR /nDCG，生成看 Faithfulness / Answer Relevance / Context Precision。

* LLM judge 需要校准过的提示词与结构化输出；忠实度不依赖参考答案，适合我们这种 "答案多样但必须忠于原文" 的场景。

* 引用要单独算：引用精确率（给出的引用是否真的支持）与引用召回率（该引的是否都引了）。

**决策**：50 条自建集，七类分布，双人标注 + 冻结版本；CI 只跑检索与拒答（快），生成类指标跑夜间任务。

来源：[RAG 评测：20-50 条回归集](https://www.mlflow.org/articles/tags/rag-performance-review/)、[Ragas 指标与用法](https://docs.ragas.io/en/latest/getstarted/rag_eval/)、[Context Precision/Recall 定义](https://docs.ragas.io/en/latest/howtos/integrations/griptape/)

## 4. 采纳矩阵



| 方案 / 做法                        | 结论      | 理由                      | 替代或后续                      |
| ------------------------------ | ------- | ----------------------- | -------------------------- |
| RAGFlow 平台本体                   | 不采用     | 平台耦合重、存储抽象与 PG 锁定冲突     | 借它的解析 / 分块 / 引用设计          |
| DeepDoc 式版面分析                  | 采用（借思想） | 表格文档解析质量决定上限            | 用 PaddleOCR-VL 实现          |
| pgvector HNSW                  | 采用      | 单库、生态成熟、0.8 支持迭代扫描      | 数据量涨到千万级再评估 pgvectorscale  |
| `iterative_scan=relaxed_order` | 采用      | 成员过滤选择性高，必须防 "返回不足"     | `max_scan_tuples` 调到 20000 |
| ParadeDB `pg_search`           | 暂不      | AGPL、额外扩展、规模不需要 BM25 引擎 | 召回不达标时写 ADR 再引入            |
| zhparser                       | 不采用     | 词典更新需重建连接池              | pg\_jieba（`jiebacfg`）      |
| bge-m3 dense+sparse            | 采用      | 一次编码两路信号，中文与专名兼顾        | colbert 不落库                |
| bge-m3 colbert                 | 不采用     | 存储膨胀、收益被重排覆盖            | 需要时再加                      |
| bge-reranker-v2-m3             | 采用      | 568M，CPU 可跑，top-30 成本可控 | GPU 可选加速                   |
| 固定长度切块                         | 不采用     | 会切断表格与指标行               | 结构感知 + 父子块                 |
| LangGraph 链式 RAG               | 不采用     | 检索失败无法自纠                | 有界自我修正图 + PostgresSaver    |
| 让模型自己写来源                       | 不采用     | 会产生 "真文件名 + 错结论"        | 句柄 + 服务端校验                 |
| 进程内定时器                         | 不采用     | 重启丢失、多实例重复              | DB 规则 + occurrence + 轮询    |
| Celery                         | 不采用     | 单机场景过重，需 broker         | 同上，`SKIP LOCKED`           |
| 云 OCR / 云 LLM 默认开启             | 不采用     | 敏感个人信息出域                | 默认关闭，显式开关 + 提示             |
| 待确认队列                          | 采用      | 抽取必然有错，错误要可见            | 置信度分档 + 修改留痕               |
| 就诊材料导出                         | 采用（M3）  | 同类产品验证的高价值输出            | 一页式 PDF，全字段可溯源             |

## 5. 仍未解决的问题



1. **长期趋势的归一化**：不同医院同一项目的写法差异（"ALT" / "谷丙转氨酶" / "丙氨酸氨基转移酶"）需要词典 + 模糊匹配，词典覆盖率决定趋势功能可用性。M2 先用 200 项常用指标词典，后续从数据里补。

2. **跨页表格**：PaddleOCR-VL 1.5 已支持跨页表格合并，但体检报告常把 "小结" 插在两张表之间，合并规则需要真实样本验证。

3. **参考区间的性别 / 年龄差异**：同一项目男女区间不同，抽取时必须绑定成员属性，不能只存一个区间。

4. **中文 BM25 的真实收益**：sparse + tsvector 是否够，需要 50 条评测集上的对照实验，M2 出结论。

## 更新记录



* 2026-11-29：初版。基于 PRD 的六项技术选型完成调研，形成 C1-C8 与采纳矩阵。