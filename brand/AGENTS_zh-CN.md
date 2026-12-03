# brand/（中文备份）

hotpot 健康家 品牌资产的唯一来源：Logo SVG、应用图标、社交图与品牌手册。

## 目录

| 路径 | 作用 |
| --- | --- |
| `README.md` | 品牌策略、命名、配色、语气、使用规则 |
| `index.html` | 可视化品牌手册，浏览器直接打开 |
| `assets/logo-mark.svg` | 主图标，透明底 |
| `assets/logo-mark-inverse.svg` | 深色底反白图标 |
| `assets/logo-mark-mono.svg` | 单色图标 |
| `assets/logo-lockup.svg` | 浅色底横版组合 |
| `assets/logo-lockup-inverse.svg` | 深色底横版组合 |
| `assets/icon-512.png` | 应用/社交头像位图 |
| `assets/og-image.png` | 1200×630 社交预览 |

## 修改规则

1. 先改 SVG 源文件；不要手工给 PNG 改色或重画。
2. `hotpot` 全小写，与 `健康家` 之间留一个半角空格。
3. 保留“房子轮廓 + 心跳线”，不要拆成两个图标。
4. PNG 用 Chrome headless 从临时 HTML 渲染，再用 `sips` 缩放；命令写进提交信息。
5. 产物同步到 `frontend/public/` 与 `website/assets/`，不允许副本分叉。
6. 规则变化时，同时更新 `README.md` 与本文件。

## 验收

- 24px 与 512px 下图标仍可辨认。
- 横版组合在 96px 宽下仍可读。
- 深青底用反白版，纸白底用主版。
- OG 图内没有小于 8px 的文字。
- 任何位置都不出现旧名“家庭健康知识库”。

## 边界

- 不加渐变、发光、浮雕、投影。
- 不用标志暗示医疗机构背书、医院合作或诊断能力。
- 不在复杂照片上直接放标志；需要纯色或模糊底。
