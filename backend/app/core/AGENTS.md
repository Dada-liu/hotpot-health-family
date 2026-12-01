# AGENTS.md — core

- `config.py` is the only place reading env vars. Add a field, a default, a validator, `.env.example`, and the table in `docs/10`.
- Never log secrets, request bodies, member data. `logging.py` is JSON by design so log shipping stays parseable.
- `AppError` codes are API contract. Add new codes to `docs/06` section 4.4.
- Security primitives (hashing, CSRF comparison) must use constant-time comparison; do not hand-roll crypto.
- `middleware.py` order matters: RequestId outermost, then CSRF, then Session. Changing order requires a test.
