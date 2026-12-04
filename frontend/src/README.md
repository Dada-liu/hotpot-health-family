# frontend/src/

单页应用源码。上层结构见 [../README.md](../README.md)，UI 规则见 [../../docs/11-frontend-guidelines.md](../../docs/11-frontend-guidelines.md)。

```
src/
├── api/          fetch 封装（自动带 X-CSRF-Token）+ 手写类型
├── components/   通用组件：对话框、空态、查看器、趋势图、提醒表单
├── stores/       Pinia：session（restore / login / bootstrap / logout）
├── utils/        年龄、性别、头像首字、文档与提醒文案
├── views/        七个路由页面
├── router.ts     路由与未登录守卫
├── styles.css    design token + 基础组件 + App Shell
├── App.vue       侧栏、顶栏、铃铛、路由出口
└── main.ts       挂载入口
```

## 约定

- 类型手写在 `api/types.ts`，尚未接 OpenAPI codegen；改接口时前后端同一次提交改。
- 所有写请求走 `api/client.ts`，CSRF 头不散落在组件里。
- 颜色、字号、间距只用 `styles.css` 的 CSS 变量；不写字面色值，不引 UI 框架。
- 每个数据视图写全四态：加载、空、错误、有数据。
- 破坏性操作必须用 `<dialog>` 说明后果并要求输入名称；禁止 `alert/confirm/prompt`。
- 权限只做展示层隐藏，服务端仍是唯一判定方。

## 命令

```bash
npm run dev      # 5173，/api 代理到 8000
npm run typecheck
npm run build
```
