# marketing/

Commercial kit for hotpot 健康家: one-pager, pitch deck, pricing, GTM, sales, launch copy, metrics.

## What lives here

| Path | Role |
| --- | --- |
| `README.md` | Index, usage order, brand baseline |
| `one-pager.html` / `hotpot-健康家-一页纸.pdf` | A4 leave-behind |
| `pitch-deck.html` / `hotpot-健康家-合作推介.pdf` | 10-slide partner deck |
| `gtm-plan.md` | 90-day launch plan, channels, budget |
| `pricing.md` | Tiers, packaging, unit economics, service boundaries |
| `personas.md` | Three ICPs, triggers, objections |
| `competitive-landscape.md` | Alternatives, positioning, moat |
| `sales-playbook.md` | Qualification, demo script, objections, emails |
| `launch-kit.md` | Press release, GitHub release, social, email |
| `metrics.md` | North star, funnel, experiments, weekly report |
| `assets/` | Shared marks and social image |

## How to change it

1. Read `pricing.md` before changing any number. Never promise an unbuilt capability.
2. Keep the medical boundary in every asset: no diagnosis, no prescription, no "replace a doctor".
3. Use `hotpot 健康家` exactly; no old name, no `Hotpot` capitalization.
4. Keep the price disclaimer: "首发建议价，最终以正式报价为准。"
5. When editing HTML, preserve the brand tokens in `brand/README.md`; do not introduce new colors.
6. Re-export PDFs after HTML changes:
   ```bash
   "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
     --headless=new --disable-gpu --no-pdf-header-footer \
     --print-to-pdf=marketing/hotpot-健康家-一页纸.pdf \
     "file://$PWD/marketing/one-pager.html"
   ```
7. Check one-pager at 900×1300 and deck at 1440×900 before committing.

## Claims policy

- Product claims must map to a shipped capability or be labeled as roadmap.
- Customer quotes must be anonymized and authorized; synthetic examples must say so.
- Market numbers need a source and a year; no invented TAM.
- Do not use "100% 准确", "替代医生", "永久免费", "绝对安全".

## Boundaries

- No paid medical advertising, diagnosis claims, or patient solicitation.
- No real family data, hospital names, or identifiable screenshots.
- No discounting that breaks the service model without a written exception.
