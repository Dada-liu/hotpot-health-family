# skeletons — 加载骨架组件

骨架屏必须复用真实页面的外层布局与行/卡片尺寸：加载前后占位不换结构、第一行落点一致，不靠淡入动画掩盖跳动。

## 组件

| 组件 | 用途 | 参数 |
| --- | --- | --- |
| `SkeletonLine.vue` | 单行 shimmer 线 | `width`、`height` |
| `SkeletonRows.vue` | 列表行骨架（对齐 `.doc-row` / `.reminder-row` 的 padding 与 min-height） | `rows`、`rowHeight`、`avatar`、`actions`、`framed`（false 时无卡片壳、用分隔线，适合 result-panel / timeline） |
| `SkeletonCard.vue` | 卡片骨架（标题 + N 行 + 可选 footer，尺寸同 `.card`） | `lines`、`footer`、`minHeight` |

## 约定

- 骨架根节点带 `aria-busy="true"` 和 `.visually-hidden` 的"正在加载…"。
- 根节点统一挂 `.skeleton-root`：前 80ms 透明、120ms 淡入，数据在 80ms 内返回时不闪骨架；只动 opacity，不动布局。
- 页面根节点加 `.page-shell`（桌面 `min-height: calc(100vh - 68px)`），短页面加载前后都至少占满视口。
- page-head 常驻：加载时标题/说明/按钮已在位，数据回来不再生头部。
- 真实行补稳定 min-height：`.member-card` 176、`.doc-row` 64、`.reminder-row` 64、`.settings__card` 168；骨架用同一 class 或同尺寸。
- 禁止"一个 card + 正在加载…"或裸 `skeleton--line` 充当整页 loading。
