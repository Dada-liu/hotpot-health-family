# AGENTS.md — components/skeletons（中文镜像）

复用真实页面布局的加载骨架。规则：

- 骨架必须复用真实页面的外层布局与行/卡片尺寸（同 class 或同尺寸）；数据到达前后第一行落点一致。
- 禁止用"一个 card + 正在加载…"或几行裸 `skeleton--line` 充当整页 loading。
- 骨架根节点必须带 `aria-busy="true"`、`.visually-hidden` 的"正在加载…"和 `.skeleton-root`（80ms 延迟 + 120ms 纯 opacity 淡入；不做布局动画，不给 RouterView 加过渡）。
- 页面根节点用 `.page-shell`，短页面加载时也撑满视口。
- 真实行保持稳定 min-height（member-card 176 / doc-row 64 / reminder-row 64 / settings__card 168）；改这些值时同步骨架。
- page-head 加载时常驻，数据回来不重建头部。
- 新骨架形状要登记到本目录 README 和 `docs/11-frontend-guidelines.md` §5/§7。
