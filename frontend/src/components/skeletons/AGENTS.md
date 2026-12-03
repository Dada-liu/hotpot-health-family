# AGENTS.md — components/skeletons

Loading skeletons that mirror the real page layout. Rules:

- A skeleton must reuse the real page's outer layout and row/card dimensions (same classes or same sizes). The first content row must land at the same y before and after data arrives.
- Never ship a loading branch that is a single card with "正在加载…" or a few bare `skeleton--line` rows for a whole page.
- Every skeleton root carries `aria-busy="true"`, a `.visually-hidden` "正在加载…", and the `.skeleton-root` class (80ms delay + 120ms opacity-only fade; no layout animation, no RouterView transitions).
- Page roots use `.page-shell` so short pages keep viewport height while loading.
- Real rows keep stable min-heights (member-card 176 / doc-row 64 / reminder-row 64 / settings__card 168); keep skeletons in sync when these change.
- Keep page-head rendered during loading; do not re-mount the header when data arrives.
- New skeleton shape? Add it here and to `docs/11-frontend-guidelines.md` §5/§7.
