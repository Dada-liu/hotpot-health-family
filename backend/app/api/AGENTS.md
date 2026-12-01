# AGENTS.md — api

- Every new endpoint: request/response schema in `schemas.py`, auth dependency in the signature, integration test, and an entry in `docs/06` section 4.
- Authorization happens here, never only in the frontend. Object-level checks go through `deps.get_accessible_member`.
- Return `404 not_found` for both missing and forbidden members; do not leak existence.
- Money is integer cents; dates are `date`; timestamps are timezone-aware.
- Do not add a second error shape. Use `AppError`.
- Keep `/api/openapi.json` stable: renaming a field is a breaking change for the generated frontend types.
