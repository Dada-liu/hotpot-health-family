# AGENTS.md — components/controls

Custom-rendered replacements for native form controls. Rules:

- Never reintroduce a user-visible native `<select>`, `type="date"`, `type="datetime-local"`, `type="number"`, `type="file"`, `type="checkbox"`, or `<datalist>` anywhere in `src/`. Hidden inputs inside these components (checkbox, file) are the only allowed exception.
- Popovers must render through `popover.ts` (fixed positioning, outside-click / Esc / page-scroll close). A scroll whose target is inside the component root (the panel scrolling itself) must NOT close it. Do not position panels absolutely inside `.dialog__body` — they will be clipped.
- Esc inside a popover must not close the surrounding `<dialog>`; `popover.ts` already stops propagation. Keep it that way.
- Keyboard support is part of the contract: arrows + Enter + Esc at minimum; calendar also uses PageUp/PageDown. Verify with a keyboard-only pass before handing off.
- Style with tokens from `styles.css` only; keep each control's styles scoped.
- `v-model` is the only data channel; parents own validation copy unless the control documents otherwise (`AppFilePicker` owns type/size errors).
- New control? Add it to this directory's `README.md` table and to `docs/11-frontend-guidelines.md`.
