# AGENTS.md — eval

- Questions are append-only. To fix a wrong gold label, create `qa_v1.jsonl`; never edit a frozen file.
- `gold_chunk_ids` must come from the running system, not from guesswork; a question without gold is not frozen.
- Never put real documents or real values in the dataset. Use synthetic families.
- The runner writes a JSON report with metrics, config, git sha, and failure ids — same shape as docs/08 section 7.
- CI gates on the fast subset; full runs are nightly.
