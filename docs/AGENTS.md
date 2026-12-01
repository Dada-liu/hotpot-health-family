# AGENTS.md — docs layer

This directory is the contract layer. Code will be written against it; nothing here is decorative.

# What lives here

- `01-requirements.md`: product scope. The only place where "what the user gets" is defined.
- `02-community-research.md`: an append-only research record. Conclusions may be superseded; the original reasoning stays.
- `03`..`09`: contracts (architecture, pipeline, retrieval/QA, data model, scheduling, evaluation, security).
- `10-implementation.md`: the plan. It may change freely; contracts may not.
- `11-frontend-guidelines.md`: the UI contract. Changing a token or a component rule means changing `frontend/src/styles.css` in the same change, and the accessibility checklist must still pass.

# Rules for editing

1. Never edit `../PRD.md`. It is the user's input. If a requirement is ambiguous, resolve it in `01-requirements.md` and note the assumption under "假设与待确认".
2. Numbering is stable. Do not renumber files; add `11-*.md` for a new topic and register it in `README.md` and `../README.md`.
3. A contract change requires three things in the same commit: the edited contract, a "影响" note listing affected modules/tables/endpoints, and an update to any dependent doc.
4. Schema changes require a migration note in `06-data-model-and-api.md` (forward and rollback) before any code migration is written.
5. Threshold changes (k values, gate scores, timeouts) must record the old value and the reason, in the same table row.
6. Every external claim (a number, a library behaviour, a version) carries a source link. Prefer primary sources: upstream docs, RFCs, official announcements, the repository itself.
7. Diagrams are ASCII. No image files in `docs/`.
8. Keep `README.md` (index) in sync when adding or renaming a doc.

# Style

- Simplified Chinese prose. English for identifiers, field names, endpoints, and algorithms.
- Prefer statements over adjectives. No "强大", "智能", "无缝". If a claim cannot be measured, delete it.
- Tables for enumerations and thresholds; short paragraphs for reasoning; ADRs for decisions with a real cost.
- Every FR/NFR in `01` must have a verifiable acceptance sentence.

# Review checklist before you finish a doc change

- [ ] Does the doc answer a question a new engineer would actually ask?
- [ ] Is every number either measured, sourced, or labelled as a target?
- [ ] Are failure modes and their user-visible behaviour described?
- [ ] Does the change contradict `06`, `05`, or `09`? If yes, fix all of them.
- [ ] Are the index files updated?
