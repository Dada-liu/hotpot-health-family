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

const isBootstrap = computed(() => mode.value === "bootstrap");

const emailError = computed(() =>
  email.value.length > 0 && !email.value.includes("@") ? "请输入完整邮箱地址" : "",
);
const passwordError = computed(() => {
  if (isBootstrap.value && password.value.length > 0 && password.value.length < 10) {
    return "口令至少 10 位";
  }
  return "";
});

const canSubmit = computed(() => {
  if (busy.value) return false;
  if (!email.value.includes("@")) return false;
  if (isBootstrap.value) {
    return householdName.value.trim().length > 0 && password.value.length >= 10;
  }
  return password.value.length > 0;
});

function switchMode(next: "login" | "bootstrap") {
  mode.value = next;
  error.value = "";
}

async function submit() {
  if (!canSubmit.value) return;
  busy.value = true;
  error.value = "";
  try {
    if (isBootstrap.value) {
      await session.bootstrap(householdName.value.trim(), email.value.trim(), password.value);
    } else {
      await session.login(email.value.trim(), password.value);
    }
    router.push({ name: "members" });
  } catch (err) {
    if (err instanceof ApiError && err.code === "already_initialized") {
      mode.value = "login";
      error.value = "这个家庭已经初始化过，请直接登录。";
    } else if (err instanceof ApiError && err.code === "account_locked") {
      error.value = "登录失败次数过多，请 10 分钟后再试。";
    } else {
      error.value = err instanceof ApiError ? err.message : "网络异常，请稍后重试";
    }
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <div class="auth">
    <section class="auth__intro">
      <div class="auth__brand">
        <img :src="'/logo-mark.svg'" alt="" width="36" height="36" />
        <span><small>hotpot</small>健康家</span>
      </div>
      <p class="auth__tagline">把家人的健康，留在自己家里。</p>
      <h1 class="auth__title">一家人的体检报告、病历和费用，收在一个能问出答案的地方。</h1>
      <ul class="auth__points">
        <li>
          <span class="auth__mark" aria-hidden="true">1</span>
          <span><strong>每个结论都能回到原文</strong>回答里点引用，直接跳到报告的某一页。</span>
        </li>
        <li>
          <span class="auth__mark" aria-hidden="true">2</span>
          <span><strong>存在本机，默认不外发</strong>不需要云账号，数据只在这台电脑上。</span>
        </li>
        <li>
          <span class="auth__mark" aria-hidden="true">3</span>
          <span><strong>查不准就说不知道</strong>没有依据时不猜，直接告诉你缺哪份报告。</span>
        </li>
      </ul>
    </section>

    <section class="auth__panel">
      <div class="auth__card">
        <div class="auth__brand auth__mobile-brand">
          <img :src="'/logo-mark.svg'" alt="" width="36" height="36" />
          <span><small>hotpot</small>健康家</span>
        </div>
        <div>
          <h2>{{ isBootstrap ? "初始化家庭档案" : "登录" }}</h2>
          <p class="muted" style="margin-top: 4px">
            {{ isBootstrap ? "第一次使用，先创建家庭和你自己的账号。" : "用初始化时设置的邮箱和口令登录。" }}
          </p>
        </div>

        <div v-if="error" class="alert alert--error" role="alert">
          <span class="alert__icon" aria-hidden="true">!</span>
          <div class="alert__body">{{ error }}</div>
        </div>

        <form class="stack" novalidate @submit.prevent="submit">
          <div v-if="isBootstrap" class="field">
            <label class="field__label" for="household">
              家庭名称<span class="req" aria-hidden="true">*</span>
            </label>
            <input
              id="household"
              v-model="householdName"
              class="input"
              maxlength="120"
              autocomplete="organization"
              required
            />
            <p class="field__hint">例如「王家」，只用于显示。</p>
          </div>

          <div class="field">
            <label class="field__label" for="email">
              邮箱<span class="req" aria-hidden="true">*</span>
            </label>
            <input
              id="email"
              v-model="email"
              class="input"
              type="email"
              autocomplete="username"
              :aria-invalid="Boolean(emailError)"
              required
            />
            <p v-if="emailError" class="field__error">{{ emailError }}</p>
          </div>

          <div class="field">
            <label class="field__label" for="password">
              口令<span class="req" aria-hidden="true">*</span>
            </label>
            <input
              id="password"
              v-model="password"
              class="input"
              type="password"
              :autocomplete="isBootstrap ? 'new-password' : 'current-password'"
              :aria-invalid="Boolean(passwordError)"
              :aria-describedby="isBootstrap ? 'password-hint' : undefined"
              required
            />
            <p v-if="isBootstrap" id="password-hint" class="field__hint">
              至少 10 位。没有找回流程，请自己记牢。
            </p>
            <p v-if="passwordError" class="field__error">{{ passwordError }}</p>
          </div>

          <button class="btn btn--primary" type="submit" :disabled="!canSubmit">
            {{ busy ? "处理中…" : isBootstrap ? "创建并进入" : "登录" }}
          </button>
        </form>

        <p class="auth__meta">
          <template v-if="isBootstrap">
            已经初始化过？<a href="#" @click.prevent="switchMode('login')">直接登录</a>
          </template>
          <template v-else>
            第一次使用？<a href="#" @click.prevent="switchMode('bootstrap')">初始化家庭档案</a>
          </template>
        </p>
      </div>
    </section>
  </div>
</template>
