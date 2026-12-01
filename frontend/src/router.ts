import { createRouter, createWebHistory } from "vue-router";
import { useSessionStore } from "@/stores/session";
import LoginView from "@/views/LoginView.vue";
import AskView from "@/views/AskView.vue";
import DocumentDetailView from "@/views/DocumentDetailView.vue";
import DocumentsView from "@/views/DocumentsView.vue";
import MembersView from "@/views/MembersView.vue";

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/login", name: "login", component: LoginView, meta: { public: true } },
    { path: "/", name: "members", component: MembersView },
    { path: "/documents", name: "documents", component: DocumentsView },
    { path: "/documents/:id", name: "document-detail", component: DocumentDetailView, props: true },
    { path: "/ask", name: "ask", component: AskView },
  ],
});

router.beforeEach(async (to) => {
  const session = useSessionStore();
  if (!session.ready) await session.restore();
  if (!to.meta.public && !session.isAuthed) return { name: "login" };
  if (to.name === "login" && session.isAuthed) return { name: "members" };
  return true;
});

export default router;
