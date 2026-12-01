# frontend/

Vue 3 + Vite + TypeScript + Pinia + Vue Router。UI 规则见 [docs/11-frontend-guidelines.md](../docs/11-frontend-guidelines.md)，本文件只讲结构。

M0 两条路由：

- `/login`：登录 / 首次初始化家庭，同一个页面的两种模式
- `/`：成员列表、新增、删除（删除需输入姓名确认）

```
src/
├── api/          fetch 封装（自动带 X-CSRF-Token）、手写类型
├── components/   AppDialog、EmptyState、MemberFormDialog、ConfirmDeleteDialog
├── stores/       session（restore / login / bootstrap / logout）
├── utils/        年龄、性别、头像首字
├── views/        LoginView、MembersView
├── router.ts     路由守卫：未登录跳 /login
└── styles.css    token + 基础组件 + App Shell
```

## 视觉实现方式

- 所有颜色、字号、间距走 `styles.css` 里的 CSS 变量，组件不写字面色值。
- 布局是固定侧栏（232px）+ 顶栏（56px）+ 内容区（最大 960px）；`<960px` 侧栏折成顶部导航。
- 基础控件用类名（`.btn`、`.input`、`.card`、`.badge`、`.alert`、`.empty`），重复三次以上再抽 Vue 组件。
- 对话框用原生 `<dialog>` + `showModal()`，焦点管理与 Esc 由浏览器负责。
- M0 不引 UI 框架；M1 做文档查看器时若引 Element Plus，只能接 token，不允许出现第二套圆角与间距。

## 状态

每个数据视图必须写全四态：加载（骨架）、空（标题 + 说明 + 唯一主操作）、错误（原因 + 重试）、有数据。M0 的实现见 `MembersView`。

## 命令

```bash
npm install
npm run dev      # 5173，/api 代理到 8000
npm run build    # vue-tsc --noEmit && vite build
```
