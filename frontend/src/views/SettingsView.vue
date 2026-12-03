<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { ApiError } from "@/api/client";
import {
  getReindexStatus,
  getSettings,
  saveSettings,
  startReindex,
  testSettings,
} from "@/api/settings";
import type {
  HouseholdConfig,
  ReindexStatus,
  SectionStatus,
  SettingsSection,
  SettingsSnapshot,
} from "@/api/types";
import EmptyState from "@/components/EmptyState.vue";
import AppCheckbox from "@/components/controls/AppCheckbox.vue";
import AppNumberField from "@/components/controls/AppNumberField.vue";
import SkeletonLine from "@/components/skeletons/SkeletonLine.vue";
import { useSessionStore } from "@/stores/session";

const session = useSessionStore();

const snapshot = ref<SettingsSnapshot | null>(null);
const form = ref<HouseholdConfig | null>(null);
const loading = ref(true);
const loadError = ref("");
const saving = ref(false);
const saveError = ref("");
const toast = ref("");
const testing = ref<Partial<Record<SettingsSection, boolean>>>({});
const testResults = ref<Partial<Record<SettingsSection, SectionStatus>>>({});
const reindex = ref<ReindexStatus | null>(null);
const reindexError = ref("");

let toastTimer: number | undefined;
let pollTimer: number | undefined;

const SECTION_META: { key: SettingsSection; title: string; desc: string }[] = [
  { key: "embed", title: "嵌入", desc: "把档案文本转成向量，供语义检索。维度固定 1024。" },
  { key: "rerank", title: "重排", desc: "对召回候选按相关度重排，决定哪些证据进答案。" },
  { key: "llm", title: "生成", desc: "基于证据生成回答；温度越低越贴近原文。" },
  { key: "ocr", title: "OCR", desc: "扫描件文字识别；文本层过薄的页才会走 OCR。" },
  { key: "retrieval", title: "检索参数", desc: "字面与向量两路召回的数量与融合常数。" },
];

function isPrivateUrl(url: string): boolean {
  try {
    const host = new URL(url).hostname;
    if (host === "localhost" || host === "::1" || host === "[::1]") return true;
    const parts = host.split(".").map((piece) => Number(piece));
    if (parts.length !== 4 || parts.some((n) => Number.isNaN(n))) return false;
    if (parts[0] === 127 || parts[0] === 10) return true;
    if (parts[0] === 172 && parts[1] >= 16 && parts[1] <= 31) return true;
    return parts[0] === 192 && parts[1] === 168;
  } catch {
    return false;
  }
}

const externalFields = computed<string[]>(() => {
  if (!form.value) return [];
  const entries: [string, string][] = [
    ["embed.base_url", form.value.embed.base_url],
    ["rerank.base_url", form.value.rerank.base_url],
    ["llm.base_url", form.value.llm.base_url],
  ];
  return entries.filter(([, url]) => !isPrivateUrl(url)).map(([field]) => field);
});

const dirty = computed(() => {
  if (!snapshot.value || !form.value) return false;
  return JSON.stringify(form.value) !== JSON.stringify(snapshot.value.config);
});

const embedModelChanged = computed(() => {
  if (!snapshot.value || !form.value) return false;
  return form.value.embed.model !== snapshot.value.config.embed.model;
});

function sourceOf(section: SettingsSection, field: string): string {
  return snapshot.value?.sources[`${section}.${field}`] === "db" ? "数据库" : "默认";
}

function statusOf(section: SettingsSection): SectionStatus | null {
  return testResults.value[section] ?? snapshot.value?.health[section] ?? null;
}

async function load() {
  loading.value = true;
  loadError.value = "";
  try {
    const data = await getSettings();
    snapshot.value = data;
    form.value = structuredClone(data.config);
    reindex.value = data.reindex;
    if (data.reindex.state === "running") startPolling();
  } catch (error) {
    loadError.value = error instanceof ApiError ? error.message : "加载设置失败，请重试";
  } finally {
    loading.value = false;
  }
}

function showToast(message: string) {
  toast.value = message;
  if (toastTimer) window.clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => {
    toast.value = "";
  }, 4000);
}

function resetSection(section: SettingsSection) {
  if (!snapshot.value || !form.value) return;
  form.value[section] = structuredClone(snapshot.value.defaults[section]) as never;
  testResults.value[section] = undefined;
}

async function runTest(section: SettingsSection) {
  if (!form.value) return;
  testing.value = { ...testing.value, [section]: true };
  try {
    const { results } = await testSettings([section], form.value);
    testResults.value = { ...testResults.value, [section]: results[section] };
  } catch (error) {
    testResults.value = {
      ...testResults.value,
      [section]: {
        ok: false,
        latency_ms: 0,
        detail: error instanceof ApiError ? error.message : "测试请求失败",
        model: null,
        dim: null,
      },
    };
  } finally {
    testing.value = { ...testing.value, [section]: false };
  }
}

async function save() {
  if (!snapshot.value || !form.value || saving.value) return;
  saving.value = true;
  saveError.value = "";
  try {
    const data = await saveSettings(snapshot.value.revision, form.value);
    snapshot.value = data;
    form.value = structuredClone(data.config);
    reindex.value = data.reindex;
    testResults.value = {};
    showToast("已生效，下一条问答使用新配置");
  } catch (error) {
    if (error instanceof ApiError && error.code === "revision_conflict") {
      saveError.value = "配置已被其他人修改，请刷新页面后再改。";
    } else if (error instanceof ApiError) {
      saveError.value = error.message;
    } else {
      saveError.value = "保存失败，请重试";
    }
  } finally {
    saving.value = false;
  }
}

function startPolling() {
  if (pollTimer) window.clearInterval(pollTimer);
  pollTimer = window.setInterval(async () => {
    try {
      const status = await getReindexStatus();
      reindex.value = status;
      if (status.state !== "running") {
        if (pollTimer) window.clearInterval(pollTimer);
        pollTimer = undefined;
        await load();
      }
    } catch {
      // 轮询失败等下一轮
    }
  }, 1000);
}

async function runReindex() {
  reindexError.value = "";
  try {
    reindex.value = await startReindex();
    startPolling();
  } catch (error) {
    reindexError.value = error instanceof ApiError ? error.message : "启动重建失败";
  }
}

onMounted(load);

onBeforeUnmount(() => {
  if (toastTimer) window.clearTimeout(toastTimer);
  if (pollTimer) window.clearInterval(pollTimer);
});
</script>

<template>
  <section v-if="!session.isOwner" class="stack">
    <EmptyState title="没有权限" description="设置仅家庭档案维护者可见，请联系维护者调整模型配置。" />
  </section>

  <section v-else class="stack settings page-shell">
    <header class="page-head">
      <div>
        <h1>设置</h1>
        <p class="page-head__desc">
          当前家庭的模型与检索参数。保存后立即生效，不需要重启服务。
        </p>
      </div>
    </header>

    <div v-if="loading" class="stack skeleton-root" aria-busy="true">
      <span class="visually-hidden">正在加载…</span>
      <div v-for="i in 5" :key="i" class="card settings__card settings__card--skeleton">
        <header class="settings__card-head">
          <div style="flex: 1; display: grid; gap: 8px">
            <SkeletonLine width="120px" :height="18" />
            <SkeletonLine width="55%" />
          </div>
          <div class="settings__card-actions">
            <span class="skeleton" style="width: 76px; height: 36px; border-radius: 8px"></span>
            <span class="skeleton" style="width: 76px; height: 36px; border-radius: 8px"></span>
          </div>
        </header>
        <div class="form-grid">
          <div class="field">
            <SkeletonLine width="80px" />
            <span class="skeleton" style="height: 44px; border-radius: 8px"></span>
          </div>
          <div class="field">
            <SkeletonLine width="80px" />
            <span class="skeleton" style="height: 44px; border-radius: 8px"></span>
          </div>
        </div>
      </div>
    </div>

    <div v-else-if="loadError" class="alert alert--error" role="alert">
      <span class="alert__icon" aria-hidden="true">!</span>
      <div class="alert__body">{{ loadError }}</div>
      <div class="alert__action">
        <button class="btn btn--sm" type="button" @click="load">重试</button>
      </div>
    </div>

    <template v-else-if="snapshot && form">
      <div v-if="externalFields.length > 0" class="alert alert--error" role="alert">
        <span class="alert__icon" aria-hidden="true">!</span>
        <div class="alert__body">
          {{ externalFields.join("、") }} 指向公网地址：保存后档案文本会被发送到外部服务。
          <template v-if="!snapshot.allow_external">
            当前部署未开启 FHK_ALLOW_EXTERNAL，包含公网地址的配置无法保存。
          </template>
        </div>
      </div>

      <div v-if="embedModelChanged" class="alert alert--warn" role="alert">
        <span class="alert__icon" aria-hidden="true">!</span>
        <div class="alert__body">
          嵌入模型已修改：保存后旧向量不能用于语义检索，需要重建索引才能恢复。
        </div>
      </div>

      <div
        v-else-if="snapshot.embed_stale_chunks > 0 || reindex?.state === 'running'"
        class="alert alert--warn"
        role="alert"
      >
        <span class="alert__icon" aria-hidden="true">!</span>
        <div class="alert__body">
          <template v-if="reindex?.state === 'running'">
            正在重建向量索引：{{ reindex.done }} / {{ reindex.total }}。
          </template>
          <template v-else-if="reindex?.state === 'failed'">
            上次重建失败（{{ reindex.error }}）。待重建 {{ snapshot.embed_stale_chunks }} 条，
            期间语义检索降级为字面检索。
          </template>
          <template v-else>
            有 {{ snapshot.embed_stale_chunks }} 条向量与当前嵌入模型不一致，
            重建完成前语义检索降级为字面检索。
          </template>
          <p v-if="reindexError" class="field__error" role="alert">{{ reindexError }}</p>
        </div>
        <div class="alert__action">
          <button
            v-if="reindex?.state !== 'running'"
            class="btn btn--sm"
            type="button"
            @click="runReindex"
          >
            重建索引
          </button>
        </div>
      </div>

      <div v-for="meta in SECTION_META" :key="meta.key" class="card settings__card">
        <header class="settings__card-head">
          <div>
            <h2 class="settings__card-title">
              {{ meta.title }}
              <span
                v-if="meta.key !== 'retrieval'"
                class="badge"
                :class="statusOf(meta.key)?.ok ? 'badge--brand' : 'badge--warn'"
              >
                {{ statusOf(meta.key)?.ok ? "可用" : statusOf(meta.key) ? "不可用" : "未测试" }}
              </span>
            </h2>
            <p class="settings__card-desc">{{ meta.desc }}</p>
          </div>
          <div v-if="meta.key !== 'retrieval'" class="settings__card-actions">
            <button
              class="btn btn--sm"
              type="button"
              :disabled="testing[meta.key]"
              @click="runTest(meta.key)"
            >
              {{ testing[meta.key] ? "测试中…" : "测试连接" }}
            </button>
            <button class="btn btn--ghost btn--sm" type="button" @click="resetSection(meta.key)">
              恢复默认
            </button>
          </div>
        </header>

        <p
          v-if="meta.key !== 'retrieval' && testResults[meta.key]"
          class="settings__test-result"
          :class="{ 'settings__test-result--fail': !testResults[meta.key]?.ok }"
          role="status"
        >
          {{ testResults[meta.key]?.detail }}（{{ testResults[meta.key]?.latency_ms }}ms）
        </p>

        <div class="form-grid">
          <template v-if="meta.key === 'embed'">
            <div class="field span-2">
              <label class="field__label" for="embed-base-url">
                服务地址<span class="settings__src">{{ sourceOf("embed", "base_url") }}</span>
              </label>
              <input id="embed-base-url" v-model="form.embed.base_url" class="input" />
            </div>
            <div class="field">
              <label class="field__label" for="embed-model">
                模型<span class="settings__src">{{ sourceOf("embed", "model") }}</span>
              </label>
              <input id="embed-model" v-model="form.embed.model" class="input" />
            </div>
            <div class="field">
              <label class="field__label" for="embed-dim">向量维度（只读）</label>
              <input id="embed-dim" class="input" :value="form.embed.dim" disabled />
            </div>
            <div class="field">
              <label class="field__label" for="embed-timeout">
                超时（秒）<span class="settings__src">{{ sourceOf("embed", "timeout_s") }}</span>
              </label>
              <AppNumberField
                id="embed-timeout"
                v-model="form.embed.timeout_s"
                :min="1"
                :max="120"
                :step="1"
              />
            </div>
            <div class="field">
              <label class="field__label" for="embed-batch">
                批大小<span class="settings__src">{{ sourceOf("embed", "batch_size") }}</span>
              </label>
              <AppNumberField
                id="embed-batch"
                v-model="form.embed.batch_size"
                :min="1"
                :max="256"
                :step="1"
              />
            </div>
          </template>

          <template v-else-if="meta.key === 'rerank'">
            <AppCheckbox v-model="form.rerank.enabled" class="span-2">
              启用重排（关闭后问答按融合分数排序）
            </AppCheckbox>
            <div class="field span-2">
              <label class="field__label" for="rerank-base-url">
                服务地址<span class="settings__src">{{ sourceOf("rerank", "base_url") }}</span>
              </label>
              <input id="rerank-base-url" v-model="form.rerank.base_url" class="input" />
            </div>
            <div class="field">
              <label class="field__label" for="rerank-model">模型（展示）</label>
              <input id="rerank-model" v-model="form.rerank.model" class="input" />
              <p class="field__hint">服务端加载的模型不由此处切换。</p>
            </div>
            <div class="field">
              <label class="field__label" for="rerank-timeout">
                超时（秒）<span class="settings__src">{{ sourceOf("rerank", "timeout_s") }}</span>
              </label>
              <AppNumberField
                id="rerank-timeout"
                v-model="form.rerank.timeout_s"
                :min="1"
                :max="60"
                :step="1"
              />
            </div>
            <div class="field">
              <label class="field__label" for="rerank-top-n">
                进答案条数<span class="settings__src">{{ sourceOf("rerank", "top_n") }}</span>
              </label>
              <AppNumberField
                id="rerank-top-n"
                v-model="form.rerank.top_n"
                :min="1"
                :max="30"
                :step="1"
              />
            </div>
            <div class="field">
              <label class="field__label" for="rerank-candidate-k">
                重排候选数<span class="settings__src">{{ sourceOf("rerank", "candidate_k") }}</span>
              </label>
              <AppNumberField
                id="rerank-candidate-k"
                v-model="form.rerank.candidate_k"
                :min="1"
                :max="100"
                :step="1"
              />
            </div>
          </template>

          <template v-else-if="meta.key === 'llm'">
            <div class="field span-2">
              <label class="field__label" for="llm-base-url">
                服务地址<span class="settings__src">{{ sourceOf("llm", "base_url") }}</span>
              </label>
              <input id="llm-base-url" v-model="form.llm.base_url" class="input" />
            </div>
            <div class="field">
              <label class="field__label" for="llm-model">
                模型<span class="settings__src">{{ sourceOf("llm", "model") }}</span>
              </label>
              <input id="llm-model" v-model="form.llm.model" class="input" />
            </div>
            <div class="field">
              <label class="field__label" for="llm-temperature">
                温度（0–1）<span class="settings__src">{{ sourceOf("llm", "temperature") }}</span>
              </label>
              <AppNumberField
                id="llm-temperature"
                v-model="form.llm.temperature"
                :min="0"
                :max="1"
                :step="0.1"
              />
            </div>
            <div class="field">
              <label class="field__label" for="llm-timeout">
                超时（秒）<span class="settings__src">{{ sourceOf("llm", "timeout_s") }}</span>
              </label>
              <AppNumberField
                id="llm-timeout"
                v-model="form.llm.timeout_s"
                :min="1"
                :max="300"
                :step="1"
              />
            </div>
          </template>

          <template v-else-if="meta.key === 'ocr'">
            <AppCheckbox v-model="form.ocr.enabled" class="span-2">
              启用 OCR（关闭后扫描页将留在待核对）
            </AppCheckbox>
            <div class="field">
              <label class="field__label" for="ocr-min-chars">
                文本层阈值（字符）<span class="settings__src">{{ sourceOf("ocr", "min_text_chars") }}</span>
              </label>
              <AppNumberField
                id="ocr-min-chars"
                v-model="form.ocr.min_text_chars"
                :min="0"
                :max="2000"
                :step="1"
              />
              <p class="field__hint">页面文本低于此字符数才走 OCR。</p>
            </div>
            <div class="field">
              <label class="field__label" for="ocr-dpi">
                渲染 DPI<span class="settings__src">{{ sourceOf("ocr", "dpi") }}</span>
              </label>
              <AppNumberField
                id="ocr-dpi"
                v-model="form.ocr.dpi"
                :min="100"
                :max="600"
                :step="10"
              />
            </div>
            <div class="field">
              <label class="field__label" for="ocr-engine">识别引擎（只读）</label>
              <input id="ocr-engine" class="input" :value="form.ocr.engine" disabled />
            </div>
          </template>

          <template v-else>
            <div class="field">
              <label class="field__label" for="ret-dense-k">
                向量召回数<span class="settings__src">{{ sourceOf("retrieval", "dense_k") }}</span>
              </label>
              <AppNumberField
                id="ret-dense-k"
                v-model="form.retrieval.dense_k"
                :min="1"
                :max="200"
                :step="1"
              />
            </div>
            <div class="field">
              <label class="field__label" for="ret-lexical-k">
                字面召回数<span class="settings__src">{{ sourceOf("retrieval", "lexical_k") }}</span>
              </label>
              <AppNumberField
                id="ret-lexical-k"
                v-model="form.retrieval.lexical_k"
                :min="1"
                :max="100"
                :step="1"
              />
            </div>
            <div class="field">
              <label class="field__label" for="ret-rrf-k">
                融合常数 RRF-k<span class="settings__src">{{ sourceOf("retrieval", "rrf_k") }}</span>
              </label>
              <AppNumberField
                id="ret-rrf-k"
                v-model="form.retrieval.rrf_k"
                :min="1"
                :max="200"
                :step="1"
              />
            </div>
            <div class="field">
              <label class="field__label" for="ret-final-k">
                进答案上限<span class="settings__src">{{ sourceOf("retrieval", "final_k") }}</span>
              </label>
              <AppNumberField
                id="ret-final-k"
                v-model="form.retrieval.final_k"
                :min="1"
                :max="50"
                :step="1"
              />
            </div>
          </template>
        </div>
      </div>

      <div class="settings__savebar card">
        <div class="settings__savebar-info">
          <template v-if="saveError">
            <p class="field__error" role="alert">{{ saveError }}</p>
          </template>
          <template v-else>
            当前版本 r{{ snapshot.revision }}<span v-if="dirty">，有未保存的修改</span>
          </template>
        </div>
        <button class="btn btn--primary" type="button" :disabled="!dirty || saving" @click="save">
          {{ saving ? "保存中…" : "保存设置" }}
        </button>
      </div>
    </template>

    <div v-if="toast" class="settings__toast" role="status">{{ toast }}</div>
  </section>
</template>

<style scoped>
.settings {
  padding-bottom: 32px;
}

.settings__card {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-height: 168px;
}

.settings__card--skeleton {
  min-height: 168px;
}

.settings__card-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
  flex-wrap: wrap;
}

.settings__card-title {
  font-size: 17px;
  font-weight: 600;
  display: flex;
  align-items: center;
  gap: 8px;
}

.settings__card-desc {
  color: var(--ink-2);
  font-size: 14px;
  margin-top: 4px;
}

.settings__card-actions {
  display: flex;
  gap: 8px;
}

.settings__src {
  margin-left: 8px;
  font-size: 12px;
  font-weight: 400;
  color: var(--ink-3);
}

.settings__test-result {
  font-size: 14px;
  color: var(--brand);
}

.settings__test-result--fail {
  color: var(--danger);
}

.settings__savebar {
  position: sticky;
  bottom: 16px;
  z-index: 10;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
  box-shadow: var(--shadow-pop);
}

.settings__savebar-info {
  color: var(--ink-2);
  font-size: 14px;
}

.settings__toast {
  position: fixed;
  right: 24px;
  bottom: 24px;
  background: var(--ink);
  color: var(--surface);
  padding: 12px 16px;
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-pop);
  font-size: 14px;
  z-index: 20;
}
</style>
