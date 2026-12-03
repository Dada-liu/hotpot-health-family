# AGENTS.md — store

- `docs/06` is the schema contract. Changing a column means changing the doc, the model, and adding a migration in the same change.
- Every migration needs a working `downgrade()`; destructive migrations are two-step (add + backfill, then drop).
- No business logic here: no HTTP, no permissions, no LLM calls.
- Index changes are performance changes: note the reason in the migration docstring.
- Do not use `create_all()` outside tests.
- Document/member deletion must go through `purge.py` (child rows + stored files); never leave structured rows queryable after a delete.
