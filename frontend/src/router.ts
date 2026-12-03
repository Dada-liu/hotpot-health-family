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
