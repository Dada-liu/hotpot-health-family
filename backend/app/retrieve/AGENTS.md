# app/retrieve

Retrieval layer. M3: hybrid recall (pg_trgm lexical + dense vector via Ollama),
RRF fusion, rerank via the standalone service; M2 adds an overview aggregation
entry point.

- `lexical_hits()` builds terms from analyte aliases, latin tokens and 2/3-grams,
  recalls with `ILIKE` OR, ranks by `similarity(text, question)` then doc date.
- `dense_hits()` embeds the question (same model as ingest), recalls with
  `dense <=> :q` under `SET LOCAL hnsw.ef_search = 80`; household/member/
  `is_current`/`dense IS NOT NULL` all filter in SQL.
- `rrf_fuse()` merges rankings with k=60, w_dense=1.0, w_lexical=0.7; keeps
  candidates in ≥2 lists or single-list top 10.
- `hybrid_hits()` runs both, falls back to lexical-only with `degradations=
  ["embedding"]` when the embedder is down. It does NOT decide "found or not".
- `rerank_pass()` reorders fused candidates via the rerank service, returns top 8.
  No absolute score gate (measured uncalibratable, see docs/05 §4.3); returns
  None on outage so callers keep fused order + degrade.
- `lab_rows()` reads structured rows for one member and analyte, excluding
  rejected rows, ordered by measured time.
- `doc_label()` renders citation titles.

## Boundaries

- No sparse track: no sparse vector model, so `sparsevec`/`tsv` columns stay
  uncreated (docs/06 M3 note). Fusion is two-way.
- "Found or not" is decided by the generation node's sufficiency output (docs/05
  §6.2 grade semantics); when generation is unavailable the caller gates on
  lexical presence. Never add an absolute similarity threshold here.
- Read only `is_current = true` chunks; never mutate chunk text here.
- No coreference handling; that needs conversation state and belongs to `qa`.
