# AGENTS.md — models

- Each service is stateless: request in, vectors/blocks out, no database access.
- Pin model revision and return it in responses; `chunk.model_rev` records it, and a change triggers a reindex.
- `embed` must return dense and sparse in one pass; do not call two models for one chunk.
- Timeouts and batch limits are part of the contract: 32 for embed, 50 for rerank, rerank timeout 3s.
- Never log document text; log counts, durations, model revision.
