# models/rerank

Rerank service: re-ranks 20-30 recalled candidates by relevance to the
question, drops candidates below the threshold, returns top 8 for the answer.

- Model: `BAAI/bge-reranker-v2-m3` (568M, multilingual, loaded via
  sentence-transformers CrossEncoder, ~2.2GB first download).
- Interface: `POST /rerank`, body `{"query": str, "passages": [str, ...<=50]}`
  → `{"results": [{"index": 0, "score": 0.9}], "model": ...}`. Scores are
  sigmoid relevance; the gate is `min_rerank_score` (calibrated to 0.05 in
  search.py, see docs/05 §4.3 M3 note).
- Run: `make rerank` (shares the repo `.venv`; per ADR-10 weights load only
  in this process, the API process has zero torch dependency).
- Timeout contract: the backend client (`app/models/rerank.py`) times out
  after 5s; on outage the caller falls back to RRF fused order with
  `degraded=true`.
- Model files: looks for a local cache at
  `data/models/models/BAAI--bge-reranker-v2-m3` under the repo root first;
  otherwise loads by model name from HuggingFace (when the network is
  restricted, pre-download with
  `HF_ENDPOINT=https://hf-mirror.com HF_HUB_DISABLE_XET=1`). hf-mirror's Xet
  backend times out for this repo, so ModelScope is the verified path:
  `snapshot_download('BAAI/bge-reranker-v2-m3', cache_dir='data/models')`.

## Why not Qwen3-Reranker-0.6B

Qwen3-Reranker-0.6B was the first candidate and was rejected on measured
grounds (numbers in docs/05 §4.3 M3 note):

1. **Wrong scoring contract**: the model's scoring head is sentence-transformers'
   LogitScore module (true/false logits at the last token), producing unbounded
   outputs; FlagEmbedding's `FlagReranker` looks for a `score.weight` head,
   silently initializes a random one when absent (scores become meaningless);
   transformers v5's renamed Qwen3 modeling has the same silent-init problem.
2. **Fails calibration**: even correctly loaded, its scores on whole-page
   chunks spread -3.9 to +4.8 for gold-relevant and -5 to -9 for absent
   content; after sigmoid, pairing with the 0.20 threshold kills every
   paraphrase question ("血脂高不高" scores 0.019).
3. bge-reranker-v2-m3 ships native sigmoid scores: gold >= 0.084, absent <=
   0.024, cleanly separated.

## Files

- `server.py`: FastAPI + CrossEncoder; loads weights at startup and warms up
  once.
- `requirements.txt`: sentence-transformers / torch / transformers (<5) with
  size and version-pitfall notes.
