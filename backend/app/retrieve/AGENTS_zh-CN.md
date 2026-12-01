# app/retrieve

检索层。M3：混合召回（pg_trgm 字面 + Ollama dense 向量）、RRF 融合、独立重排服务；M2 起另有概览聚合入口。

- `lexical_hits()` 用指标别名、拉丁词、2/3-gram 构词，`ILIKE` OR 召回，`similarity(text, question)` + 文档日期降序。
- `dense_hits()` 用与导入同一模型嵌入问题，`SET LOCAL hnsw.ef_search = 80` 下按 `dense <=> :q` 召回；household/member/`is_current`/`dense IS NOT NULL` 全部在 SQL 里过滤。
- `rrf_fuse()` 按 k=60、w_dense=1.0、w_lexical=0.7 融合；只保留至少两路出现的候选或单路前 10。
- `hybrid_hits()` 跑两路，嵌入不可用退回纯字面并记 `degradations=["embedding"]`。本函数不裁决"有没有答案"。
- `rerank_pass()` 用重排服务对融合候选排序，取 top 8；不做绝对分数门控（实测不可校准，见 docs/05 第 4.3 节 M3 注记）；服务不可用返回 None，调用方退回融合原序并标降级。
- `lab_rows()` 按成员 + 指标读结构化行，排除 rejected，按测量时间排序。
- `doc_label()` 渲染引用标题。

## 边界

- 没有 sparse 路：没有稀疏向量模型，`sparsevec`/`tsv` 列未建（docs/06 M3 注记），融合是两路。
- "有没有答案"由生成节点的 sufficiency 输出裁决（docs/05 第 6.2 节 grade 语义）；生成不可用时由调用方按字面命中门控。不要在这里加绝对相似度阈值。
- 只读 `is_current = true` 的 chunk；不要在这里改 chunk 文本。
- 不做指代消解；那是会话状态的事，归 `qa`。
