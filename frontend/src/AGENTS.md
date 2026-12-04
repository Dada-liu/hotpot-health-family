# AGENTS.md — frontend/src

Read `docs/11-frontend-guidelines.md` before any visual change; this is the short version for the source tree.

# Rules

- TypeScript strict, no `any`. API shapes live in `src/api/types.ts`; they are hand-written until OpenAPI codegen lands. Change the backend schema and this file in the same commit.
- Every mutating request goes through `src/api/client.ts` so `X-CSRF-Token` is never forgotten.
- Use tokens from `styles.css`. No raw hex, no arbitrary font sizes, no off-grid spacing (4/8/12/16/24/32/48).
- Every data view has four states: loading (skeleton), empty (title + one-sentence why + one primary action), error (cause + retry), and data.
- Never encode meaning in colour alone; pair it with a word or an icon.
- Destructive actions use `<dialog>` and require typing the member name. No `alert/confirm/prompt`.
- Do not put authorization logic here; hiding a button is courtesy, the server decides.
- Keep the bundle small: no UI kit, no chart library; `TrendChart` is hand-written SVG.
- Before handoff: `npm run typecheck && npm run build`, plus a keyboard-only pass through the changed screen.
