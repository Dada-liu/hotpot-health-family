<script setup lang="ts">
import { computed } from "vue";
import { useRoute, useRouter } from "vue-router";
import { useSessionStore } from "@/stores/session";

const session = useSessionStore();
const route = useRoute();
const router = useRouter();

const isPublic = computed(() => Boolean(route.meta.public));
const where = computed(() => (route.name === "members" ? "家庭成员" : ""));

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
        <RouterLink class="nav__item" :class="{ 'is-active': route.name === 'members' }" to="/">
          <span class="nav__dot" aria-hidden="true"></span>
          家庭成员
        </RouterLink>
        <span class="nav__item is-disabled" aria-disabled="true">
          <span class="nav__dot" aria-hidden="true"></span>
          文档库
          <span class="nav__soon">M1</span>
        </span>
        <span class="nav__item is-disabled" aria-disabled="true">
          <span class="nav__dot" aria-hidden="true"></span>
          问答
          <span class="nav__soon">M1</span>
        </span>
        <span class="nav__item is-disabled" aria-disabled="true">
          <span class="nav__dot" aria-hidden="true"></span>
          提醒
          <span class="nav__soon">M2</span>
        </span>
      </nav>

      <div class="sidebar__foot">
        档案只保存在这台电脑上，默认不外发。<br />
        删除成员会一并删除其报告。
      </div>
    </aside>

    <div class="main">
      <header class="topbar">
        <span class="topbar__where">{{ where }}</span>
        <div class="topbar__user">
          <span>{{ session.user?.email }}</span>
          <button class="btn btn--ghost btn--sm" type="button" @click="logout">退出</button>
        </div>
      </header>

      <main class="content">
        <RouterView />
      </main>
    </div>
  </div>
</template>
