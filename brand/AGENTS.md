# brand/

Source of truth for the hotpot 健康家 identity: logo SVGs, app icons, social image, and the brand book.

## What lives here

| Path | Role |
| --- | --- |
| `README.md` | Brand strategy, naming, palette, voice, usage rules |
| `index.html` | Visual brand book; open directly in a browser |
| `assets/logo-mark.svg` | Primary mark, transparent |
| `assets/logo-mark-inverse.svg` | Inverse mark for dark backgrounds |
| `assets/logo-mark-mono.svg` | Single-color mark |
| `assets/logo-lockup.svg` | Horizontal lockup, light background |
| `assets/logo-lockup-inverse.svg` | Horizontal lockup, dark background |
| `assets/icon-512.png` | Raster app/social avatar |
| `assets/og-image.png` | 1200×630 social preview |

## How to change it

1. Edit the SVG source first; never recolor or redraw the PNG by hand.
2. Keep `hotpot` lowercase, one half-width space before `健康家`.
3. Preserve the house outline + heartbeat line; do not split them into separate marks.
4. Render PNGs with Chrome headless from a temporary HTML page, then `sips` to resize. Record the command in the commit message.
5. Copy final assets to `frontend/public/` and `website/assets/`; do not let copies drift.
6. Update `README.md` and this file if a rule changes.

## Checks

- Mark reads at 24px and 512px.
- Lockup reads at 96px wide.
- On `#0F766E`, use the inverse variant; on `#FFFDF8`, use the primary.
- No text below 8px in the OG image.
- No old name "家庭健康知识库" anywhere.

## Boundaries

- Do not add gradients, glows, bevels, or drop shadows to the mark.
- Do not use the mark to imply medical endorsement, hospital affiliation, or diagnostic claims.
- Do not put the mark on busy photography without a solid or blurred backing.
