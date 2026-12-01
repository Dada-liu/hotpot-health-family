<script setup lang="ts">
import { computed, ref } from "vue";
import { useRouter } from "vue-router";
import { ApiError } from "@/api/client";
import { useSessionStore } from "@/stores/session";

const session = useSessionStore();
const router = useRouter();

const mode = ref<"login" | "bootstrap">("login");
const householdName = ref("我家");
const email = ref("");
const password = ref("");
const busy = ref(false);
const error = ref("");

const canSubmit = computed(() => email.value.includes("@") && password.value.length >= 10);
const title = computed(() => (mode.value === "login" ? "登录" : "初始化家庭档案"));

async function submit() {
  busy.value = true;
  error.value = "";
  try {
    if (mode.value === "login") {
      await session.login(email.value, password.value);
    } else {
      await session.bootstrap(householdName.value, email.value, password.value);
    }
    router.push({ name: "members" });
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : "网络异常，请稍后重试";
    if (err instanceof ApiError && err.code === "already_initialized") {
      mode.value = "login";
    }
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <section class="card stack" style="max-width: 420px; margin: 48px auto">
    <div>
      <h1>{{ title }}</h1>
      <p class="muted">数据保存在这台电脑上，默认不外发。</p>
    </div>

    <form class="stack" @submit.prevent="submit">
      <div v-if="mode === 'bootstrap'">
        <label for="household">家庭名称</label>
        <input id="household" v-model="householdName" autocomplete="organization" />
      </div>

      <div>
        <label for="email">邮箱</label>
        <input id="email" v-model="email" type="email" autocomplete="username" required />
      </div>

      <div>
        <label for="password">口令（至少 10 位，字母数字混合）</label>
        <input
          id="password"
          v-model="password"
          type="password"
          :autocomplete="mode === 'login' ? 'current-password' : 'new-password'"
          required
        />
      </div>

      <p v-if="error" class="error" role="alert">{{ error }}</p>

      <button class="primary" type="submit" :disabled="busy || !canSubmit">
        {{ busy ? "处理中…" : mode === "login" ? "登录" : "创建并进入" }}
      </button>
    </form>

    <p class="muted">
      <template v-if="mode === 'login'">
        第一次使用？<a href="#" @click.prevent="mode = 'bootstrap'">初始化家庭档案</a>
      </template>
      <template v-else>
        已有账号？<a href="#" @click.prevent="mode = 'login'">直接登录</a>
      </template>
    </p>
  </section>
</template>
