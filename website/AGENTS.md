# website/

Static marketing site for hotpot 健康家, served by GitHub Pages.

## What lives here

| Path | Role |
| --- | --- |
| `index.html` | Home page: hero, pain, flow, features, privacy, scenarios, pricing, FAQ, CTA |
| `styles.css` | All layout and responsive rules (1020 / 820 / 620) |
| `app.js` | Nav active state only; content is visible without JS |
| `404.html` | GitHub Pages 404 |
| `agent-deploy.md` | Agent-facing local deployment runbook; discoverable only via the source `<link>` |
| `robots.txt` | Crawl policy |
| `assets/` | Logo, icons, OG image |
| `README.md` | Preview, deploy, edit rules |

## How to change it

1. Keep it build-free: plain HTML/CSS/JS, no framework, no CDN dependency.
2. Reuse `assets/logo-mark.svg` or `logo-lockup.svg`; do not create a second mark.
3. Keep the hero to one claim, one product mock, one primary CTA.
4. Every page keeps the medical disclaimer and the price disclaimer.
5. Test at 1440×900 and 390×844 with `scrollWidth === innerWidth`; check the hero mock for clipping.
6. Verify the page with JS disabled: no content may depend on scroll reveal.
7. Deploy via `.github/workflows/pages.yml`; do not add a second Pages workflow.
8. `agent-deploy.md` is the agent deployment runbook. Keep it discoverable through the source-only `<link rel="alternate">`; never add a visible nav/footer link to it.

## SEO / social

- `canonical`, `og:url`, `og:image` must be absolute and point to the deployed Pages URL.
- One `<h1>` per page; section headings in order.
- `robots.txt` allows crawl; 404 is a real page, not a redirect.
- No fake reviews, ratings, customer logos, or medical claims.

## Boundaries

- No tracking pixels or third-party analytics by default.
- No stock photos of doctors/patients implying care.
- No pricing that contradicts `marketing/pricing.md`.
