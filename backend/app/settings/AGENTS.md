# AGENTS.md — app/settings

Household-scoped model/retrieval configuration. The contract lives in
`docs/06` sections 2.7 and 4.2.3; degradation and reindex semantics in
`docs/05` sections 10.4 and 12.

- `schema.py` owns shape and bounds. `dim` and `engine` stay `Literal`
  read-only; widening them is a schema change, not a settings change.
- `base_url` fields must pass `is_private_url` unless `FHK_ALLOW_EXTERNAL`
  is on. Never persist plaintext keys; a future `api_key` must be encrypted
  with `secret_key` and GET must only expose `has_key`.
- `load_config` never raises into a request: on any failure it falls back
  to env defaults so Q&A and ingest degrade instead of 500ing.
- `save_config` stores only the diff from env defaults; identical config
  must not bump `revision`; stale `revision` is 409.
- Clients are cached by `(household_id, revision)` in `app/models/`; a
  revision change closes the old client. Do not add another cache layer.
- Reindex state is in-process memory by design (single-process deploy);
  moving to a worker means moving state into the `job` table first.
- Every new field needs: schema default, `.env` mapping only if it belongs
  in env, a row in the `docs/06` 4.2.3 table, and a test.
