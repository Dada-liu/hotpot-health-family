# AGENTS.md（中文备份）— models

- 每个服务都是无状态的：请求进、分数出，不访问数据库。
- 模型版本要固定并在响应里返回；打分口径变化（换模型或换加载器）必须在 docs/05 第 4.3 节重新校准并记录。
- 超时与批量限制是契约的一部分：单次 /rerank ≤ 50 对，调用方超时 5s。
- 绝不记录文档正文；只记条数、耗时、模型版本。
- 只用验证过的加载方式：bge-reranker-v2-m3 走 sentence-transformers CrossEncoder。FlagEmbedding 的 FlagReranker 对这个模型族会静默随机初始化打分头；transformers v5 会破坏 Qwen3-Reranker 的加载——见 models/rerank/README.md。
