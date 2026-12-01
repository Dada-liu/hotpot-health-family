# app/qa

Answer orchestration. Fixed order: guard → route → evidence → answer → citations.

- `guard.py` short-circuits five risk classes in this order: emergency,
  diagnosis, medication, legal, third party. A hit returns canned text and no
  retrieval.
- `service.py` exposes `ask(db, member, question)`: structured when the question
  names an analyte with lab rows, otherwise lexical retrieval, otherwise
  `no_answer`.

## Answer rules

- Structured answers cite rows (`kind="lab"`) with bbox; pending rows add a
  "verify the original" note.
- Narrative answers quote at most one sentence from each of up to three chunks
  and cite them as `[Sx]`.
- Refusals always have an empty `citations` list; emergency text points to 120.
- Every non-refusal answer ends with the disclaimer. `degraded` stays true while
  no model is wired in.

## Citation contract

Handles are `S1`, `S2`, ... and must match `citations[i].handle` one to one. A
citation may only reference a row or chunk actually retrieved in this request.

## Rules

- Do not reorder guards: emergency must precede diagnosis.
- For a new intent, design the no-evidence refusal before the happy path.
- Never resolve members here; authorization lives in `api/deps.py`.
