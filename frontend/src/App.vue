<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { listNotifications, markNotificationRead } from "@/api/reminders";
import type { NotificationItem } from "@/api/types";
import { useSessionStore } from "@/stores/session";
import { dueText } from "@/utils/reminders";

const session = useSessionStore();
const route = useRoute();
const router = useRouter();

const isPublic = computed(() => Boolean(route.meta.public));
const TITLES: Record<string, string> = {
  members: "家庭成员",
  "member-detail": "成员档案",
  documents: "文档库",
  "document-detail": "报告原文",
  ask: "问答",
  reminders: "提醒",
  settings: "设置",
};
const where = computed(() => TITLES[String(route.name ?? "")] ?? "");

const unread = ref(0);
const recent = ref<NotificationItem[]>([]);
const bellOpen = ref(false);

async function loadFeed() {
  if (!session.isAuthed) {
    unread.value = 0;
    recent.value = [];
    return;
  }
  try {
    const feed = await listNotifications(true);
    unread.value = feed.unread;
    recent.value = feed.items.slice(0, 4);
  } catch {
    // 铃铛失败不影响主流程
  }
}

async function openItem(item: NotificationItem) {
  bellOpen.value = false;
  try {
    await markNotificationRead(item.occurrence_id);
  } catch {
    // 已读失败也允许跳转
  }
  await loadFeed();
  router.push({ name: "reminders" });
}

let timer: number | undefined;
watch(
  () => session.isAuthed,
  (authed) => {
    if (timer) window.clearInterval(timer);
    if (!authed) {
      unread.value = 0;
      recent.value = [];
      return;
    }
    void loadFeed();
    timer = window.setInterval(loadFeed, 60_000);
  },
  { immediate: true },
);

watch(
  () => route.fullPath,
  () => {
    bellOpen.value = false;
    void loadFeed();
  },
);

function onDocumentClick(event: MouseEvent) {
  if (!bellOpen.value) return;
  const target = event.target as HTMLElement | null;
  if (!target?.closest(".bell")) bellOpen.value = false;
}

onMounted(() => {
  document.addEventListener("click", onDocumentClick);
  window.addEventListener("fhk:reminders-changed", loadFeed);
});

onBeforeUnmount(() => {
  if (timer) window.clearInterval(timer);
  document.removeEventListener("click", onDocumentClick);
  window.removeEventListener("fhk:reminders-changed", loadFeed);
});

async function logout() {
  await session.logout();
  router.push({ name: "login" });
}
</script>

<template>
  <RouterView v-if="isPublic" />

  <div v-else class="app">
    <aside class="sidebar">
      <div class="brand">
        <span class="brand__name">家庭健康知识库</span>
        <span class="brand__sub">本地档案 · 引用可回溯</span>
      </div>

      <nav class="nav" aria-label="主导航">
        <RouterLink
          class="nav__item"
          :class="{ 'is-active': route.name === 'members' || route.name === 'member-detail' }"
          to="/"
        >
          <span class="nav__dot" aria-hidden="true"></span>
          家庭成员
        </RouterLink>
        <RouterLink
          class="nav__item"
          :class="{ 'is-active': route.name === 'documents' || route.name === 'document-detail' }"
          to="/documents"
        >
          <span class="nav__dot" aria-hidden="true"></span>
          文档库
        </RouterLink>
        <RouterLink
          class="nav__item"
          :class="{ 'is-active': route.name === 'ask' }"
          to="/ask"
        >
          <span class="nav__dot" aria-hidden="true"></span>
          问答
        </RouterLink>
        <RouterLink
          class="nav__item"
          :class="{ 'is-active': route.name === 'reminders' }"
          to="/reminders"
        >
          <span class="nav__dot" aria-hidden="true"></span>
          提醒
          <span v-if="unread > 0" class="nav__count">{{ unread > 9 ? "9+" : unread }}</span>
        </RouterLink>
        <RouterLink
          v-if="session.isOwner"
          class="nav__item"
          :class="{ 'is-active': route.name === 'settings' }"
          to="/settings"
        >
          <span class="nav__dot" aria-hidden="true"></span>
          设置
        </RouterLink>
      </nav>

      <div class="sidebar__foot">
        档案只保存在这台电脑上，默认不外发。<br />
        删除成员会一并删除其报告。
      </div>
    </aside>

    <div class="main">
      <header class="topbar">
        <span class="topbar__where">{{ where }}</span>
        <div class="topbar__right">
          <div class="bell">
            <button
              class="bell__button"
              type="button"
              :aria-label="unread > 0 ? `提醒，${unread} 条未读` : '提醒'"
              :aria-expanded="bellOpen"
              @click="bellOpen = !bellOpen"
            >
              <svg
                class="bell__icon"
                viewBox="0 0 24 24"
                width="18"
                height="18"
                fill="none"
                stroke="currentColor"
                stroke-width="1.8"
                stroke-linecap="round"
                stroke-linejoin="round"
                aria-hidden="true"
              >
                <path d="M6 9a6 6 0 1 1 12 0c0 4 1.5 5.5 1.5 5.5H4.5S6 13 6 9Z" />
                <path d="M10 18a2 2 0 0 0 4 0" />
              </svg>
              <span v-if="unread > 0" class="bell__badge">{{ unread > 9 ? "9+" : unread }}</span>
            </button>
            <div v-if="bellOpen" class="bell__panel card">
              <p class="bell__title">待处理提醒</p>
              <p v-if="recent.length === 0" class="bell__empty">暂时没有到点的提醒。</p>
              <ul v-else class="bell__list">
                <li v-for="item in recent" :key="item.occurrence_id">
                  <button class="bell__item" type="button" @click="openItem(item)">
                    <span class="bell__item-title">{{ item.title }}</span>
                    <span class="bell__item-meta">
                      {{ item.member_name }} · {{ dueText(item.due_at) }}
                    </span>
                  </button>
                </li>
              </ul>
              <RouterLink class="bell__all" to="/reminders" @click="bellOpen = false">
                去提醒页处理 →
              </RouterLink>
            </div>
          </div>
          <div class="topbar__user">
            <span>{{ session.user?.email }}</span>
            <button class="btn btn--ghost btn--sm" type="button" @click="logout">退出</button>
          </div>
        </div>
      </header>

      <main class="content">
        <RouterView />
      </main>
    </div>
  </div>
</template>
