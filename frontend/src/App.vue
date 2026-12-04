<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { listNotifications, markNotificationRead } from "@/api/reminders";
import type { NotificationItem } from "@/api/types";
import { useSessionStore } from "@/stores/session";
import { dueText } from "@/utils/reminders";

const session = useSessionStore();
const route = useRoute();
const router = useRouter();

const isPublic = computed(() => Boolean(route.meta.public));

const unread = ref(0);
const recent = ref<NotificationItem[]>([]);
const bellOpen = ref(false);
const accountOpen = ref(false);

const ROLE_LABEL: Record<string, string> = {
  owner: "家庭维护者",
  member: "家庭成员",
  viewer: "只读协作者",
};
const roleLabel = computed(() =>
  session.user ? (ROLE_LABEL[session.user.role] ?? session.user.role) : "",
);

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
  (to, from) => {
    bellOpen.value = false;
    accountOpen.value = false;
    void loadFeed();
    // 记录离开页的 .main 滚动位置
    if (mainEl.value && from && from !== to) {
      scrollPositions.set(from, mainEl.value.scrollTop);
    }
    // 延迟一个宏任务再读 popstate 标记：watcher 可能先于 popstate 监听器执行，
    // 不依赖监听器注册顺序；500ms 内视为浏览器前进/后退
    setTimeout(() => {
      const isPop = Date.now() - popstateAt < 500;
      const target = isPop ? (scrollPositions.get(to) ?? 0) : 0;
      void nextTick(() => applyMainScroll(target));
    }, 0);
  },
);

function onDocumentClick(event: MouseEvent) {
  const target = event.target as HTMLElement | null;
  if (bellOpen.value && !target?.closest(".bell")) bellOpen.value = false;
  if (accountOpen.value && !target?.closest(".sidebar__account")) accountOpen.value = false;
}

function onDocumentKeydown(event: KeyboardEvent) {
  if (event.key !== "Escape") return;
  bellOpen.value = false;
  accountOpen.value = false;
}

// 窄屏两行侧栏高度不固定，打开面板时按侧栏实测底部定位
const bellPanelStyle = ref<Record<string, string>>({});
const accountPanelStyle = ref<Record<string, string>>({});

function narrowPanelStyle(): Record<string, string> {
  if (window.innerWidth > 640) return {};
  const bottom = document.querySelector(".sidebar")?.getBoundingClientRect().bottom ?? 64;
  const top = Math.round(bottom + 8);
  return { top: `${top}px`, maxHeight: `calc(100vh - ${top + 16}px)` };
}

function toggleBell() {
  bellOpen.value = !bellOpen.value;
  accountOpen.value = false;
  bellPanelStyle.value = bellOpen.value ? narrowPanelStyle() : {};
}

function toggleAccount() {
  accountOpen.value = !accountOpen.value;
  bellOpen.value = false;
  accountPanelStyle.value = accountOpen.value ? narrowPanelStyle() : {};
}

// 主内容区滚动：路由切换回顶部，前进/后退恢复历史位置（等异步内容长够再恢复）
const mainEl = ref<HTMLElement | null>(null);
const scrollPositions = new Map<string, number>();
let popstateAt = 0;

function onPopState() {
  popstateAt = Date.now();
}

function applyMainScroll(top: number) {
  const started = Date.now();
  const tryApply = () => {
    const el = mainEl.value;
    if (!el) return;
    if (el.scrollHeight - el.clientHeight >= top || Date.now() - started > 1500) {
      el.scrollTop = top;
    } else {
      setTimeout(tryApply, 50);
    }
  };
  tryApply();
}

onMounted(() => {
  document.addEventListener("click", onDocumentClick);
  document.addEventListener("keydown", onDocumentKeydown);
  window.addEventListener("popstate", onPopState);
  window.addEventListener("fhk:reminders-changed", loadFeed);
});

onBeforeUnmount(() => {
  if (timer) window.clearInterval(timer);
  document.removeEventListener("click", onDocumentClick);
  document.removeEventListener("keydown", onDocumentKeydown);
  window.removeEventListener("popstate", onPopState);
  window.removeEventListener("fhk:reminders-changed", loadFeed);
});

async function logout() {
  await session.logout();
  router.push({ name: "login" });
}

async function logoutAll() {
  await session.logoutAll();
  router.push({ name: "login" });
}
</script>

<template>
  <RouterView v-if="isPublic" />

  <div v-else class="app">
    <aside class="sidebar">
      <div class="brand">
        <img class="brand__mark" :src="'/logo-mark.svg'" alt="" width="34" height="34" />
        <div class="brand__text">
          <span class="brand__eyebrow">hotpot</span>
          <span class="brand__name">健康家</span>
          <span class="brand__sub">家庭健康档案</span>
        </div>
      </div>

      <nav class="nav" aria-label="主导航">
        <RouterLink
          class="nav__item"
          :class="{ 'is-active': route.name === 'members' || route.name === 'member-detail' }"
          to="/"
        >
          家庭成员
        </RouterLink>
        <RouterLink
          class="nav__item"
          :class="{ 'is-active': route.name === 'documents' || route.name === 'document-detail' }"
          to="/documents"
        >
          文档库
        </RouterLink>
        <RouterLink
          class="nav__item"
          :class="{ 'is-active': route.name === 'ask' }"
          to="/ask"
        >
          问答
        </RouterLink>
        <RouterLink
          class="nav__item"
          :class="{ 'is-active': route.name === 'reminders' }"
          to="/reminders"
        >
          提醒
          <span v-if="unread > 0" class="nav__count">{{ unread > 9 ? "9+" : unread }}</span>
        </RouterLink>
        <RouterLink
          v-if="session.isOwner"
          class="nav__item"
          :class="{ 'is-active': route.name === 'settings' }"
          to="/settings"
        >
          设置
        </RouterLink>
      </nav>

      <div class="sidebar__foot">
        档案只保存在这台电脑上，默认不外发。<br />
        删除成员会一并删除其报告。
      </div>

      <div class="sidebar__account">
        <div class="bell">
          <button
            class="bell__button"
            type="button"
            :aria-label="unread > 0 ? `提醒，${unread} 条未读` : '提醒'"
            :aria-expanded="bellOpen"
            @click="toggleBell"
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
          <div v-if="bellOpen" class="bell__panel card" :style="bellPanelStyle">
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
        <button
          class="account__trigger"
          type="button"
          :aria-expanded="accountOpen"
          aria-haspopup="true"
          @click="toggleAccount"
        >
          <span class="sidebar__email" :title="session.user?.email">{{ session.user?.email }}</span>
          <svg
            class="account__chevron"
            :class="{ 'account__chevron--open': accountOpen }"
            viewBox="0 0 12 8"
            width="12"
            height="8"
            aria-hidden="true"
          >
            <path d="M1 1.5 6 6.5 11 1.5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" />
          </svg>
        </button>
        <div v-if="accountOpen" class="account__panel card" :style="accountPanelStyle">
          <p class="account__label">当前账号</p>
          <p class="account__email">{{ session.user?.email }}</p>
          <p class="account__role">{{ roleLabel }}</p>
          <button class="btn btn--quiet-danger btn--sm account__logout" type="button" @click="logout">
            退出登录
          </button>
          <button class="btn btn--ghost btn--sm account__logout" type="button" @click="logoutAll">
            登出所有设备
          </button>
        </div>
      </div>
    </aside>

    <div class="main" ref="mainEl">
      <main class="content">
        <RouterView />
      </main>
    </div>
  </div>
</template>
