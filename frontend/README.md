# frontend/

Vue 3 + Vite + TypeScript + Pinia + Vue Router。M0 只有两个页面：

- `/login`：登录 / 首次初始化家庭（同一个页面切换模式）
- `/`：成员列表、新增、删除（删除需输入姓名确认）

```
src/
├── api/       fetch 封装（自动带 X-CSRF-Token）、手写类型
├── stores/    session（restore / login / bootstrap / logout）
├── views/     LoginView、MembersView
├── router.ts  路由守卫：未登录跳 /login
└── styles.css 朴素样式，保证对比度与可读性
```

M0 未引入 Element Plus（减少依赖）；M1 做文档导入与查看器时再引入。类型目前手写，M1 改为从 `/api/openapi.json` 生成。

开发：`npm run dev`（5173，`/api` 代理到 8000）；构建：`npm run build`（先 `vue-tsc` 再 `vite build`）。
