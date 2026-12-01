# AGENTS.md — backend

FastAPI + sync SQLAlchemy 2.x + Alembic + PostgreSQL. Python 3.12+ (3.14 also works locally).

# Rules

1. All settings come from `app/core/config.py`. Never call `os.getenv` elsewhere.
2. Routers do HTTP concerns only: validate, authorize, call, return. No SQL in routers beyond simple repository calls.
3. Every write endpoint is covered by `CsrfMiddleware`; do not add exemptions without a security note in `docs/09`.
4. Errors are raised as `AppError(code, message, status)` so the response keeps the `{"error": {...}}` shape.
5. Never log member names, document text, money amounts, or question text. Log ids and counts.
6. Schema changes: edit `docs/06-data-model-and-api.md` first, then add a migration, then models. Migrations must be reversible.
7. `Base.metadata.create_all` is allowed in tests only.
8. A new endpoint needs a test in `tests/integration` and, if it has logic, a unit test.
9. Do not load embedding/rerank models inside the API process (ADR-10).

# Before you finish

`make lint && make typecheck && make test` all green.
