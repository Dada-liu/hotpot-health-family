# AGENTS.md — frontend

- TypeScript strict. No `any`; API shapes live in `src/api/types.ts` until codegen lands in M1.
- All mutating requests go through `src/api/client.ts` so the CSRF header is never forgotten.
- Every data view has four states: loading, empty, error, and (from M1) offline.
- Forms need labels, `role="alert"` for errors, and keyboard submit.
- Do not put authorization logic here; hide buttons only as a courtesy, the server decides.
- Keep the bundle small: no UI kit until M1, no chart library until M2.
