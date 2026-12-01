# AGENTS.md（中文备份）— frontend

- TypeScript 严格模式，禁止 `any`；M1 代码生成落地前，接口类型集中放在 `src/api/types.ts`。
- 所有写请求必须走 `src/api/client.ts`，避免漏带 CSRF 头。
- 每个数据页面四态：loading、空、错误，（M1 起）离线。
- 表单要有 label、错误用 `role="alert"`、支持键盘提交。
- 不在前端做权限判断；隐藏按钮只是礼貌，最终以服务端为准。
- 控制体积：M1 前不引 UI 框架，M2 前不引图表库。
