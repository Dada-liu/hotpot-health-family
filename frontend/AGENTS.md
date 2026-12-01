# AGENTS.md — frontend

Read `docs/11-frontend-guidelines.md` before changing anything visual. This file is the short version.

- TypeScript strict. No `any`; API shapes live in `src/api/types.ts` until codegen lands in M1.
- All mutating requests go through `src/api/client.ts` so the CSRF header is never forgotten.
- Every data view has four states: loading (skeleton), empty (title + one-sentence why + exactly one primary action), error (cause + retry), and data.
- Use tokens from `styles.css`. Never write raw hex, arbitrary font sizes, or off-grid spacing (use 4/8/12/16/24/32/48).
- Base text is 16px; body contrast ≥7:1; clickable targets ≥44px; focus ring must stay visible.
- Never encode meaning in colour alone: pair it with a word or an icon.
- Forms: label outside the input and always visible, optional fields marked "（可选）", errors inline with `role="alert"` and a next step.
- Destructive actions need a `<dialog>` that states the consequence and asks the user to type the name. No `alert/confirm/prompt`.
- Do not put authorization logic here; hiding a button is courtesy, the server decides.
- Keep the bundle small: no UI kit until M1, no chart library until M2.
- Before handing off: `npm run build` green, keyboard-only pass through the changed screen.
