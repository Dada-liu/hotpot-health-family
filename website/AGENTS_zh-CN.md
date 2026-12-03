# website/（中文备份）

hotpot 健康家 官网，纯静态，由 GitHub Pages 托管。

## 目录

| 路径 | 作用 |
| --- | --- |
| `index.html` | 首页：hero、痛点、流程、功能、隐私、场景、价格、FAQ、CTA |
| `styles.css` | 全站布局与响应式断点（1020 / 820 / 620） |
| `app.js` | 仅导航高亮；内容不依赖 JS 可见 |
| `404.html` | GitHub Pages 404 |
| `agent-deploy.md` | Agent 本地部署指南（仅通过 HTML source 的 link 发现） |
| `robots.txt` | 抓取策略 |
| `assets/` | 标志、图标、OG 图 |
| `README.md` | 预览、部署、修改规则 |

## 修改规则

1. 保持无构建：纯 HTML/CSS/JS，不引入框架、不依赖 CDN。
2. 只用 `assets/logo-mark.svg` 或 `logo-lockup.svg`，不另造图标。
3. 首屏只放一句主张、一个产品示意、一个主 CTA。
4. 每页保留医疗免责声明与价格免责声明。
5. 在 1440×900 与 390×844 下检查 `scrollWidth === innerWidth`，并检查 hero 示意是否被裁切。
6. 禁用 JS 检查一次：内容不能依赖滚动 reveal 才可见。
7. 只通过 `.github/workflows/pages.yml` 部署，不加第二套 Pages 流程。
8. `agent-deploy.md` 是给 agent 的部署说明；只通过源码中的 `<link rel="alternate">` 暴露，不要加可见的导航或页脚链接。

## SEO / 社交

- `canonical`、`og:url`、`og:image` 用绝对地址，指向已部署的 Pages URL。
- 每页一个 `<h1>`；标题层级按顺序。
- `robots.txt` 允许抓取；404 是真实页面，不做跳转。
- 不放假评价、评分、客户 logo 或医疗宣称。

## 边界

- 默认不接追踪像素或第三方统计。
- 不用医生/患者图库照片暗示医疗服务。
- 定价不与 `marketing/pricing.md` 冲突。
