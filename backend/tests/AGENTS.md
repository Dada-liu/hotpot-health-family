# AGENTS.md — tests

- Integration tests require a real PostgreSQL; never replace it with SQLite for behaviour that depends on PG (JSONB, partial indexes).
- Every fixture is function-scoped unless it builds immutable data; tables are truncated between tests.
- Assert on status codes, error `code`, and response shape — not on prose.
- Never commit real medical documents. Fixtures must be synthetic or irreversibly de-identified, with a note in `fixtures/README.md`.
- Time-dependent tests inject a clock; no `sleep`.
