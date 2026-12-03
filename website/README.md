# website/

hotpot 健康家官网。纯静态 HTML/CSS/JS，无构建依赖，直接由 GitHub Pages 托管。

## 本地预览

```bash
cd website
python3 -m http.server 8080
open http://127.0.0.1:8080
```

不要用 `file://` 做最终验收：部分浏览器会限制本地资源与社交 meta 的解析。Chrome headless 截图仅用于视觉检查。

## 结构

| 文件 | 用途 |
| --- | --- |
| `index.html` | 首页：hero、痛点、流程、功能、隐私、价格、FAQ、CTA |
| `styles.css` | 全站样式与响应式断点（1020 / 820 / 620） |
| `app.js` | 仅导航高亮；内容不依赖 JS 可见 |
| `404.html` | GitHub Pages 404 |
| `agent-deploy.md` | Agent 本地部署指南（仅通过 HTML source 的 link 发现） |
| `robots.txt` | 允许抓取并声明 sitemap |
| `sitemap.xml` | 单页 sitemap |
| `assets/` | 标志、图标、OG 图 |

## 部署

仓库已配置 `.github/workflows/pages.yml`：

1. push 到 `main`，且改动命中 `website/**` 或 workflow 本身。
2. Actions 构建 `website/` 为 Pages artifact。
3. GitHub Pages 发布到 `https://dada-liu.github.io/hotpot-health-family/`。

首次部署需在仓库 Settings → Pages → Build and deployment 选择 **GitHub Actions**。当前已上线：<https://dada-liu.github.io/hotpot-health-family/>。

## 修改规则

- 品牌名只写 `hotpot 健康家`；`hotpot` 小写，留空格。
- 主标语只写“把家人的健康，留在自己家里。”
- 价格必须带“首发建议价，最终以正式报价为准”。
- 医疗边界文案不可删除：不提供诊断或治疗建议；如有不适，请及时就医。
- 新页面必须复用 `assets/logo-mark.svg` 或 `logo-lockup.svg`，不另造图标。
- 改完在 1440px 与 390px 宽度各看一次；检查横向溢出、按钮换行、hero mock 裁切。
- OG 图使用绝对 URL，否则社交平台抓不到。

## 已知待办

- 增加真实产品截图（脱敏）替换 CSS mock。
- 增加“安装指南”独立页，承接“查看部署方式”的高意图流量。
- 接入表单/等待名单（当前 CTA 指向 GitHub）。
- 增加英文版（面向海外开源用户），但不做机器翻译直出。
