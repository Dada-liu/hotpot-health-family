# app/ingest

Turns one PDF into quotable text blocks and reviewable lab rows. M1 handles
text-layer PDFs only.

- `pdf.py` extracts pages, blocks, bboxes and document metadata heuristics.
- `analyte.py` matches analyte names/aliases and parses one line into
  name/value/range/unit/flag.
- `seed.py` holds the 20-analyte dictionary; migrations and tests import it.
- `chunker.py` groups blocks into chunks of ~320 chars (max 640).
- `pipeline.py` owns the state machine and persistence.

## Rules

- No OCR. A PDF without a text layer becomes `needs_review / need_ocr`; never
  emit empty results for a scan.
- Flags must not match a bare `L`; `mmol/L` would mark normal values low.
- Every failure sets `error_code`; do not swallow exceptions silently.
- Do not duplicate the analyte list. Extend `seed.py` and let the migration
  import it.
- Chunk size is a citation-granularity decision; read `docs/04` before changing
  it.
