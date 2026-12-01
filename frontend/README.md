# frontend/

Vue 3 + Vite + TypeScript + Pinia + Vue Router。UI 规则见 [docs/11-frontend-guidelines.md](../docs/11-frontend-guidelines.md)，本文件只讲结构。

M2 七条路由：

- `/login`：登录 / 首次初始化家庭，同一个页面的两种模式
- `/`：成员列表、新增、删除（删除需输入姓名确认）
- `/documents`：文档库，按成员筛选，导入 PDF，一行一份资料
- `/documents/:id`：原文页图 + bbox 高亮，右侧指标可校正、可一键确认
- `/ask`：问答，成员切换（切成员即换会话）、指代提示、答案内引用 chip、右侧来源面板
- `/members/:id`：成员健康概览，最新指标、趋势折线 + 参考带、文档时间线
- `/reminders`：提醒，待处理列表（完成 / 1 小时后 / 跳过）、规则列表（暂停 / 恢复 / 删除）、新建对话框

```
src/
├── api/          fetch 封装（自动带 X-CSRF-Token）、手写类型
├── components/   AppDialog、EmptyState、MemberFormDialog、ConfirmDeleteDialog、ConfirmActionDialog、PageViewer、TrendChart、ReminderFormDialog
├── stores/       session（restore / login / bootstrap / logout）
├── utils/        年龄、性别、头像首字、提醒文案（RRULE 说人话）
├── views/        LoginView、MembersView、MemberDetailView、DocumentsView、DocumentDetailView、AskView、RemindersView
├── router.ts     路由守卫：未登录跳 /login
└── styles.css    token + 基础组件 + App Shell
```

## M2 的交互约定

- 提醒只做站内：顶部铃铛 60 秒轮询 `GET /notifications`，未读同时显示在侧栏「提醒」上；页面内完成/顺延/跳过会广播 `fhk:reminders-changed`，铃铛立即刷新。
- 趋势图是手写 SVG：按 `series` 的点算坐标，参考区间画成浅青色带；只有 ≥2 个点才渲染，单点只显示最新值，避免一条竖线被误读成趋势。
- 多轮不做聊天记录列表：只保留 `conversation_id`，切成员或点「新对话」即清空；`context_note` 显示在答案上方，告诉用户这一轮在接哪一项。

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
