# AGENTS.md — infra

- `make up` must work from a clean checkout with only `.env` filled in. Test it before changing compose.
- Pin image tags (postgres 16, node 22, nginx 1.27); no `latest`.
- Never put secrets in compose or Dockerfiles; read them from `.env`.
- Bind published ports to `127.0.0.1`; exposing the stack requires TLS and a token (docs/09).
- Keep the API image non-root and make `/data` the only writable mount.
