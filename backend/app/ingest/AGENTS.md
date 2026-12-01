# app/ingest

Turns one PDF into quotable text blocks and reviewable lab rows. M3 handles
both text-layer PDFs and scans (per-page OCR routing).

- `pdf.py` extracts pages, blocks, bboxes and document metadata heuristics;
  `is_thin()` decides per page whether the text layer is usable; `render_pages()`
  rasterizes pages for OCR.
- `analyte.py` matches analyte names/aliases and parses one line into
  name/value/range/unit/flag.
- `seed.py` holds the 20-analyte dictionary; migrations and tests import it.
- `chunker.py` groups blocks into chunks of ~320 chars (max 640).
- `pipeline.py` owns the state machine and persistence: parse → per-page OCR
  routing (`_ocr_thin_pages()`, with y-clustering of OCR lines back into table
  rows) → structure → chunk → batch embed (`dense` + `model_rev`, failures
  leave `dense=NULL` and never fail the document) → index.

## Rules

- OCR via `app/models/ocr.py` (RapidOCR). OCR output is post-cleaned
  (NFKC + digit-group joining) because the recognizer splits digit runs.
- A page with no usable text layer and no OCR result stays thin; if the whole
  document ends up thin it becomes `needs_review / need_ocr` — never emit empty
  results for a scan, and never mark it `failed` for OCR reasons.
- Flags must not match a bare `L`; `mmol/L` would mark normal values low.
- Every failure sets `error_code`; do not swallow exceptions silently.
- Do not duplicate the analyte list. Extend `seed.py` and let the migration
  import it.
- Chunk size is a citation-granularity decision; read `docs/04` before changing
  it.
