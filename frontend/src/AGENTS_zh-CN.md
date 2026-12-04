# AGENTS.md — frontend/src（中文）

动任何视觉之前先读 `docs/11-frontend-guidelines.md`；这里是源码树的简版。

# 规则

- TypeScript strict，不用 `any`。API 类型在 `src/api/types.ts`，OpenAPI codegen 落地前是手写的；改后端 schema 时同一次提交改这里。
- 所有写请求走 `src/api/client.ts`，`X-CSRF-Token` 不能散落在组件里。
- 颜色、字号、间距只用 `styles.css` 的 token。不写字面色值，不用随意字号，不脱离 4/8/12/16/24/32/48 的栅格。
- 每个数据视图写全四态：加载（骨架）、空（标题 + 一句原因 + 唯一主操作）、错误（原因 + 重试）、有数据。
- 不只用颜色表达含义；必须配文字或图标。
- 破坏性操作用 `<dialog>` 并要求输入成员姓名；禁止 `alert/confirm/prompt`。
- 不在这里写权限判断；隐藏按钮只是礼貌，服务端才是判定方。
- 控制包体积：不引 UI 框架、不引图表库；`TrendChart` 是手写 SVG。
- 交付前：`npm run typecheck && npm run build`，并用键盘走一遍改动页面。
