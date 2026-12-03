# AGENTS.md — scripts

- Every destructive script prints what it will touch and supports a dry run before doing it.
- Never echo secrets; passphrases come from the environment.
- Scripts must be idempotent where possible and fail with a non-zero exit code on any error (`set -euo pipefail`).
- `seed_demo.py` only fills the five demo relations; it must not delete existing members. Keep `--dry-run` working.
- Restore drills run against a scratch database, never the live one.
