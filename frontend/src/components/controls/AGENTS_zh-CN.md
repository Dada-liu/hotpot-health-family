# AGENTS.md — components/controls（中文镜像）

自定义外观的表单控件，替代原生控件。规则：

- 禁止在 `src/` 重新引入用户可见的原生 `<select>`、`type="date"`、`type="datetime-local"`、`type="number"`、`type="file"`、`type="checkbox"`、`<datalist>`。唯一例外是组件内部隐藏的原生 input（复选、文件）。
- 弹层必须走 `popover.ts`（fixed 定位，外点 / Esc / 页面滚动关闭）。事件 target 在组件 root 内（面板自身滚动）时不得关闭。不要把面板绝对定位在 `.dialog__body` 内，会被裁剪。
- 弹层内的 Esc 不能连带关闭外层 `<dialog>`；`popover.ts` 已阻止冒泡，保持这一行为。
- 键盘支持是契约的一部分：至少 ↑↓/Enter/Esc；日历还要支持 PageUp/PageDown。交付前做一次纯键盘走查。
- 样式只用 `styles.css` 的 token，各控件样式 scoped。
- 数据只走 `v-model`；校验文案归父组件，除非控件自己声明（`AppFilePicker` 负责类型/大小错误）。
- 新控件要登记到本目录 `README.md` 的表格和 `docs/11-frontend-guidelines.md`。
