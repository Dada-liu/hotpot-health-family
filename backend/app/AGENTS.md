# AGENTS.md — app package

One-way dependencies: `api -> core, store`, `core -> nothing`, `store -> core (config only)`.

- Do not create `app/ingest`, `app/retrieve`, `app/qa`, `app/schedule` before M1 starts; when you do, give each its own README/AGENTS first.
- `main.py` is composition only: middleware order, routers, handlers. No business logic.
- New cross-cutting behaviour goes into `core/` as middleware or dependency, not copy-pasted per router.
