# app/qa

Answer orchestration. Fixed order: guard → route → evidence → answer → citations.

- `guard.py` short-circuits five risk classes in this order: emergency,
  diagnosis, medication, legal, third party. A hit returns canned text and no
  retrieval.
- `dialog.py` owns conversations: create, validate `member_scope`, and
  `resolve()` rewrites a pronoun-only question using the last six user messages.
- `generate.py` packs evidence (top hits, handles S1..Sn), prompts the LLM
  (English prompt, Chinese comment, docs/05 §5.2 clauses), validates citations
  (L1 handle existence — unknown handles reject the whole answer; L2 quote
  location — dropped quotes are stripped, none surviving rejects), and maps an
  empty-citations envelope to "insufficient evidence" (the docs/05 grade
  semantics: ask returns the deterministic not-found line). An answer that only
  fills the citations array without inline `[Sx]` gets the kept handles appended.
- `service.py` exposes `ask(db, member, question)`: structured when the question
  names an analyte with lab rows; otherwise hybrid recall → optional rerank →
  generate (fallback: template extraction) → no_answer when nothing survives.

## Answer rules

- Structured answers cite rows (`kind="lab"`) with bbox; pending rows add a
  "verify the original" note. Structured output is deterministic by design and
  reports `degraded=false`.
- Narrative answers come from the model with one `[Sx]` per factual sentence;
  on any model/validation failure they fall back to quoting at most one sentence
  from each of up to three chunks.
- Refusals always have an empty `citations` list; emergency text points to 120.
- Every non-refusal answer ends with the disclaimer.
- `degraded` semantics (docs/05 §10.3): false when the full model chain ran (or
  the path is deterministic); true whenever embedding/rerank/LLM degraded, with
  the reason in `note`.

## Citation contract

Handles are `S1`, `S2`, ... and must match `citations[i].handle` one to one. A
citation may only reference a row or chunk actually retrieved in this request;
the server validates handles and quote location — never trust model output.

## Multi-turn

- A conversation belongs to one member; reusing it for another member is 404.
- Rewrite only when the question names no analyte and contains a pronoun; report
  the rewrite through `context_note`.

## Rules

- Do not reorder guards: emergency must precede diagnosis.
- For a new intent, design the no-evidence refusal before the happy path.
- Never resolve members here; authorization lives in `api/deps.py`.
