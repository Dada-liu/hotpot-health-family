# frontend/

Vue 3 + Vite + TypeScript + Pinia + Vue Router。UI 规则见 [docs/11-frontend-guidelines.md](../docs/11-frontend-guidelines.md)，本文件只讲结构。

M1 五条路由：

- `/login`：登录 / 首次初始化家庭，同一个页面的两种模式
- `/`：成员列表、新增、删除（删除需输入姓名确认）
- `/documents`：文档库，按成员筛选，导入 PDF，一行一份资料
- `/documents/:id`：原文页图 + bbox 高亮，右侧指标可校正、可一键确认
- `/ask`：问答，成员切换、答案内引用 chip、右侧来源面板

```
src/
├── api/          fetch 封装（自动带 X-CSRF-Token）、手写类型
├── components/   AppDialog、EmptyState、MemberFormDialog、ConfirmDeleteDialog、ConfirmActionDialog、PageViewer
├── stores/       session（restore / login / bootstrap / logout）
├── utils/        年龄、性别、头像首字
├── views/        LoginView、MembersView、DocumentsView、DocumentDetailView、AskView
├── router.ts     路由守卫：未登录跳 /login
└── styles.css    token + 基础组件 + App Shell
```

## 视觉实现方式

- 所有颜色、字号、间距走 `styles.css` 里的 CSS 变量，组件不写字面色值。
- 布局是固定侧栏（232px）+ 顶栏（56px）+ 内容区（最大 960px）；`<960px` 侧栏折成顶部导航。
- 基础控件用类名（`.btn`、`.input`、`.card`、`.badge`、`.alert`、`.empty`），重复三次以上再抽 Vue 组件。
- 对话框用原生 `<dialog>` + `showModal()`，焦点管理与 Esc 由浏览器负责。
- 不引 UI 框架。M1 评估过 Element Plus，最终放弃：查看器只需要页图 + 绝对定位高亮，原生 CSS 足够。
- 原文不解析 PDF：后端把每页渲染成 PNG（`/api/documents/{id}/pages/{n}.png`），前端按 `width_pt/height_pt` 把 bbox 换算成百分比叠加。中文渲染交给 pymupdf，避免 pdf.js 的字体与 Worker 问题。

## 状态

每个数据视图必须写全四态：加载（骨架）、空（标题 + 说明 + 唯一主操作）、错误（原因 + 重试）、有数据。M0 的实现在 `MembersView`，M1 的文档库 / 问答同样按四态写。

## 命令

```bash
npm install
npm run dev      # 5173，/api 代理到 8000
npm run build    # vue-tsc --noEmit && vite build
```
