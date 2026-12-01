# Eval fixtures

`m1_questions.json` is the M1 regression subset (20 cases). It is consumed by
`tests/integration/test_eval_m1.py`; each case asserts an intent or a refusal
class, plus the presence of a key token in the answer.

Rules for editing:

- keep ids stable; add new cases with new ids instead of rewriting old ones;
- every guard case must keep `citations` empty, that is the contract being
  tested;
- the set is intentionally small and deterministic. Do not add cases that need
  an OCR model or an LLM, they belong to a later milestone.
