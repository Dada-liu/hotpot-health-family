<script setup lang="ts">
import { useRouter } from "vue-router";
import { useSessionStore } from "@/stores/session";

const session = useSessionStore();
const router = useRouter();

async function logout() {
  await session.logout();
  router.push({ name: "login" });
}
</script>

<template>
  <header class="topbar">
    <strong>家庭健康知识库</strong>
    <div v-if="session.isAuthed" class="stack" style="display: flex; align-items: center; gap: 12px">
      <span class="muted">{{ session.user?.email }}</span>
      <button type="button" @click="logout">退出</button>
    </div>
  </header>
  <main class="shell">
    <RouterView />
  </main>
</template>
