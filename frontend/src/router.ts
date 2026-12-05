import { createRouter, createWebHistory } from "vue-router";
import { useSessionStore } from "@/stores/session";
import LoginView from "@/views/LoginView.vue";
import AskView from "@/views/AskView.vue";
import DocumentDetailPane from "@/components/DocumentDetailPane.vue";
import DocumentsView from "@/views/DocumentsView.vue";
import MemberDetailView from "@/views/MemberDetailView.vue";
import MembersView from "@/views/MembersView.vue";
import RemindersView from "@/views/RemindersView.vue";
import SettingsView from "@/views/SettingsView.vue";

const router = createRouter({
  history: createWebHistory(),
  // 滚动复位在主内容区完成（App.vue 的 .main），window 本身不滚动，这里不再配置 scrollBehavior
  routes: [
    { path: "/login", name: "login", component: LoginView, meta: { public: true, title: "登录" } },
    { path: "/", name: "members", component: MembersView, meta: { title: "家庭成员" } },
    {
      path: "/members/:id",
      name: "member-detail",
      component: MemberDetailView,
      props: true,
      meta: { title: "成员档案" },
    },
    {
      path: "/documents",
      name: "documents",
      component: DocumentsView,
      meta: { title: "文档库" },
      children: [
        {
          path: ":id",
          name: "document-detail",
          component: DocumentDetailPane,
          props: true,
          meta: { title: "报告原文" },
        },
      ],
    },
    { path: "/ask", name: "ask", component: AskView, meta: { title: "问答" } },
    { path: "/reminders", name: "reminders", component: RemindersView, meta: { title: "提醒" } },
    {
      path: "/settings",
      name: "settings",
      component: SettingsView,
      meta: { ownerOnly: true, title: "设置" },
    },
    // 地址写错（例如手输 /members）时回首页，而不是渲染一整页空白
    { path: "/:pathMatch(.*)*", redirect: "/" },
  ],
});

router.afterEach((to) => {
  const page = typeof to.meta.title === "string" ? to.meta.title : "";
  document.title = page ? `${page} · hotpot 健康家` : "hotpot 健康家 · 家庭健康档案";
});

router.beforeEach(async (to) => {
  const session = useSessionStore();
  if (!session.ready) await session.restore();
  if (!to.meta.public && !session.isAuthed) return { name: "login" };
  if (to.name === "login" && session.isAuthed) return { name: "members" };
  if (to.meta.ownerOnly && !session.isOwner) return { name: "members" };
  return true;
});

export default router;
