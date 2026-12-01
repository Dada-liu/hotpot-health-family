# AGENTS.md — models

- Each service is stateless: request in, scores out, no database access.
- Pin model revision and return it in responses; a scoring-contract change (model or loader) must be re-calibrated and recorded in docs/05 §4.3.
- Timeouts and batch limits are part of the contract: ≤50 pairs per /rerank call, caller timeout 5s.
- Never log document text; log counts, durations, model revision.
- Verified loaders only: bge-reranker-v2-m3 via sentence-transformers CrossEncoder. FlagEmbedding's FlagReranker silently initializes a random head for this model family, and transformers v5 breaks Qwen3-Reranker loading — see models/rerank/README.md.
