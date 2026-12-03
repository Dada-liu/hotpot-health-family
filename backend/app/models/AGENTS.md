# app/models

Model client layer. Business code (ingest / retrieve / qa) gets model
capabilities only from here: no direct httpx calls to Ollama elsewhere, no
direct transformers imports outside this layer and the standalone rerank
service.

- `ollama.py`: Ollama HTTP client — `embed()` batch vectors (`/api/embed`),
  `chat()` generation (`/api/chat`). Shared by M3 vector retrieval and LLM
  generation.
- `rerank.py`: rerank service client (POST /rerank). Returns None on timeout
  or outage so callers fall back to fused scores.
- `ocr.py`: RapidOCR wrapper (onnxruntime, local inference); per-page image
  to text + line boxes.

## Rules

- Business code gets clients via `get_client_for(cfg)` / `get_reranker_for(cfg)`
  with the household `EffectiveConfig` from `app/settings`; clients are cached
  by `(household_id, revision)` and replaced on save. `get_client()` /
  `get_reranker()` remain for env-default contexts (eval scripts). Never read
  env vars here.
- Clients fail as `None` or raise `ModelUnavailable`; a model outage must
  never surface as a 500. Degradation semantics live with the caller
  (docs/05 degradation matrix).
- Clients handle protocol and retry only: no top-k decisions, no text
  rewriting.
- Reranker weights load in a separate process (models/rerank service,
  ADR-10); the API process never loads torch weights.

## Status

M3 wiring: embed (qwen3-embedding:0.6b) and llm
(qwen2.5:14b-instruct-q4_K_M) via Ollama; rerank (Qwen3-Reranker-0.6B) via
the local standalone service; ocr (RapidOCR / PP-OCR) in-process onnxruntime.
