# app/retrieve/

检索层。M1 只有字面召回，没有向量、没有重排；M2 加了一个概览聚合入口。

`overview.py`：`member_overview(db, member)` 聚合每个指标的最新值、有数值的趋势序列与文档时间线，只排除 `rejected` 行；趋势点必须带 `measured_at`，单点不画线。

`search.py` 两个入口：

- `lexical_hits(db, member, question, limit=20)`：从问题里抽指标名/别名、英文 token、中文 2/3-gram（去停用词），用 `Chunk.text ILIKE %term%` 做 OR 召回，再按 `similarity(text, question)` 降序、文档日期降序截断。得分是 `0.4 + 0.6 × 命中覆盖率`，只用于排序，不参与"能否回答"的判断。
- `lab_rows(db, member, analyte)`：按成员 + 指标取结构化行，排除 `rejected`，按测量时间升序（空的排最后）。

`doc_label()` 负责把文档元信息拼成引用标题，如"2026-03-15 化验单 · 示例市第一人民医院"。

## 为什么是 pg_trgm

本机与 CI 用的官方 `pgvector/pgvector:pg16` 镜像没有 `pg_jieba`，也没有部署分词服务。`pg_trgm` 是 PG 内置扩展，`gin (text gin_trgm_ops)` 索引即可支撑字面召回，代价是没有中文词边界——长词匹配靠 2/3-gram 与 `ILIKE`，改写问法会漏。

## 边界

- 不处理指代与省略（"他上次那个"），那需要多轮状态，M2。
- 不设相似度阈值；"有没有命中"就是全部判据，没命中交给 `qa` 回 `no_answer`。
- 不改 chunk 内容；检索只读 `is_current = true` 的块。
