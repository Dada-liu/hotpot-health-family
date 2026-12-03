import { createRouter, createWebHistory } from "vue-router";
import { useSessionStore } from "@/stores/session";
import LoginView from "@/views/LoginView.vue";
import AskView from "@/views/AskView.vue";
import DocumentDetailView from "@/views/DocumentDetailView.vue";
import DocumentsView from "@/views/DocumentsView.vue";
import MemberDetailView from "@/views/MemberDetailView.vue";
import MembersView from "@/views/MembersView.vue";
import RemindersView from "@/views/RemindersView.vue";
import SettingsView from "@/views/SettingsView.vue";

const router = createRouter({
  history: createWebHistory(),
  // 普通导航回顶部；前进/后退恢复 savedPosition。不用 smooth，避免看到滚动动画。
  // 目标页是异步加载（先渲染骨架）时高度未就绪，立即恢复会被钳到 0：
  // 轮询等文档长到足够高再恢复，最多等 1.5s（内容真的变短则按钳位落地）。
  // 用 setTimeout 而非 rAF：后台标签页 rAF 不触发，恢复会整个丢失。
  scrollBehavior(_to, _from, savedPosition) {
    if (!savedPosition) return { top: 0, left: 0 };
    return new Promise((resolve) => {
      const started = Date.now();
      const tryApply = () => {
        const needed = savedPosition.top + window.innerHeight;
        if (document.documentElement.scrollHeight >= needed || Date.now() - started > 1500) {
          resolve(savedPosition);
        } else {
          setTimeout(tryApply, 50);
        }
      };
      tryApply();
    });
  },
  routes: [
    { path: "/login", name: "login", component: LoginView, meta: { public: true } },
    { path: "/", name: "members", component: MembersView },
    { path: "/members/:id", name: "member-detail", component: MemberDetailView, props: true },
    { path: "/documents", name: "documents", component: DocumentsView },
    { path: "/documents/:id", name: "document-detail", component: DocumentDetailView, props: true },
    { path: "/ask", name: "ask", component: AskView },
    { path: "/reminders", name: "reminders", component: RemindersView },
    { path: "/settings", name: "settings", component: SettingsView, meta: { ownerOnly: true } },
  ],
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
