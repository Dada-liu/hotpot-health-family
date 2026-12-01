# app/retrieve

Retrieval layer. M1 is lexical-only: no embeddings, no reranker. M2 adds an overview
aggregation entry point.

- `overview.py` aggregates latest values, numeric series and the document
  timeline; only rejected lab rows are excluded.
- `lexical_hits()` builds terms from analyte aliases, latin tokens and 2/3-grams,
  recalls with `ILIKE` OR, ranks by `similarity(text, question)` then doc date.
  The score only orders results; it never decides whether an answer exists.
- `lab_rows()` reads structured rows for one member and analyte, excluding
  rejected rows, ordered by measured time.
- `doc_label()` renders citation titles.

## Boundaries

- `pg_trgm` because the stock pgvector image ships no Chinese segmenter and no
  tokenizer service. The cost is recall: paraphrases are missed.
- No similarity threshold. "Hit or not" is the whole decision; `qa` turns an
  empty hit list into `no_answer`.
- Read only `is_current = true` chunks; never mutate chunk text here.
- No coreference handling; that needs conversation state and belongs to M2.
