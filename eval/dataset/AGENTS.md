# AGENTS.md — eval/dataset

Evaluation assets, not fixtures for unit tests. `qa_v0.jsonl` is the 50-case draft from `docs/08-evaluation.md` appendix; it is not frozen and has no gold labels yet.

# Rules for changing this directory

- Never add real names, real medical records, or real amounts. Use synthetic or irreversibly de-identified cases only.
- `qa_v0.jsonl` is append-only in spirit: fix a wrong question by adding a new version (`qa_v1.jsonl`), not by rewriting the frozen one. `v0` stays as the draft until `frozen_at` is set.
- Every case needs `id`, `category`, `scope`, `question`, `expect`. `gold.route` must be one of `structured | narrative | refuse`.
- `gold.answer_keypoints` and `gold.gold_chunk_ids` must come from a real run over seeded documents, not from memory. An empty `gold` means the case cannot be used for metric gates.
- When freezing: set `frozen_at`, copy to the next version file, and update `docs/08-evaluation.md` §8 baseline only after the gates actually run.
- The current smoke suite is `backend/eval/m1_questions.json` + `m2_questions.json`, consumed by `backend/tests/integration/test_eval_m1.py`. If you add cases there, keep the total at 50 so `make eval-fast` stays a fast gate.
