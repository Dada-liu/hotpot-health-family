<script setup lang="ts">
import { computed, ref } from "vue";
import { sizeText } from "@/utils/documents";

const props = withDefaults(
  defineProps<{
    accept: string;
    maxSize?: number;
    disabled?: boolean;
    typeError?: string;
    id?: string;
  }>(),
  { maxSize: undefined, disabled: false, typeError: "不支持的文件类型，请重新选择", id: undefined },
);

const model = defineModel<File | null>({ default: null });

const inputEl = ref<HTMLInputElement | null>(null);
const dragOver = ref(false);
const error = ref("");

const kindLabel = computed(() => {
  if (!model.value) return "";
  const ext = model.value.name.split(".").pop()?.trim().toUpperCase() ?? "";
  return ext && ext !== model.value.name.toUpperCase() ? ext : "文件";
});

function accepts(file: File): boolean {
  const tokens = props.accept
    .split(",")
    .map((item) => item.trim().toLowerCase())
    .filter(Boolean);
  if (tokens.length === 0) return true;
  const name = file.name.toLowerCase();
  const mime = file.type.toLowerCase();
  return tokens.some((token) => {
    if (token.startsWith(".")) return name.endsWith(token);
    if (token.endsWith("/*")) return mime.startsWith(token.slice(0, -1));
    return mime === token;
  });
}

function pick(file: File | null | undefined) {
  if (!file || props.disabled) return;
  if (!accepts(file)) {
    model.value = null;
    error.value = props.typeError;
    return;
  }
  if (props.maxSize !== undefined && file.size > props.maxSize) {
    model.value = null;
    error.value = `文件超过 ${sizeText(props.maxSize)} 上限，请压缩或拆分后再导入`;
    return;
  }
  model.value = file;
  error.value = "";
}

function onChange(event: Event) {
  const input = event.target as HTMLInputElement;
  pick(input.files?.[0]);
  input.value = ""; // 允许再次选择同一文件时重新触发 change
}

function onDrop(event: DragEvent) {
  dragOver.value = false;
  if (props.disabled) return;
  pick(event.dataTransfer?.files?.[0]);
}

function clear() {
  if (props.disabled) return;
  model.value = null;
  error.value = "";
}
</script>

<template>
  <div class="app-file">
    <input
      :id="id"
      ref="inputEl"
      type="file"
      class="visually-hidden"
      :accept="accept"
      :disabled="disabled"
      tabindex="-1"
      aria-hidden="true"
      @change="onChange"
    />

    <div
      v-if="!model"
      class="app-file__zone"
      :class="{ 'app-file__zone--over': dragOver, 'app-file__zone--disabled': disabled }"
      @dragover.prevent="!disabled && (dragOver = true)"
      @dragleave="dragOver = false"
      @drop.prevent="onDrop"
    >
      <p class="app-file__hint">把文件拖到这里，或</p>
      <button
        type="button"
        class="btn btn--sm"
        :disabled="disabled"
        @click="inputEl?.click()"
      >
        选择文件
      </button>
    </div>

    <div v-else class="app-file__selected">
      <svg
        class="app-file__doc"
        viewBox="0 0 16 16"
        width="16"
        height="16"
        aria-hidden="true"
      >
        <path
          d="M3.5 1.5h6l3 3v10h-9v-13Z"
          fill="none"
          stroke="currentColor"
          stroke-width="1.3"
          stroke-linejoin="round"
        />
        <path d="M9.5 1.5v3h3" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linejoin="round" />
      </svg>
      <span class="app-file__name">{{ model.name }}</span>
      <span class="app-file__kind">{{ kindLabel }}</span>
      <span class="app-file__size">{{ sizeText(model.size) }}</span>
      <button
        type="button"
        class="btn btn--quiet-danger btn--sm"
        :disabled="disabled"
        @click="clear"
      >
        清除
      </button>
    </div>

    <p v-if="error" class="field__error" role="alert">{{ error }}</p>
  </div>
</template>

<style scoped>
.app-file {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.app-file__zone {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  min-height: 96px;
  padding: 16px;
  border: 1.5px dashed var(--line-strong);
  border-radius: var(--radius-sm);
  background: var(--surface);
  transition:
    border-color 140ms ease-out,
    background-color 140ms ease-out;
}

.app-file__zone--over {
  border-color: var(--brand);
  background: var(--brand-weak);
}

.app-file__zone--disabled {
  background: #f2f4f6;
}

.app-file__hint {
  margin: 0;
  font-size: 13px;
  color: var(--ink-3);
}

.app-file__selected {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 44px;
  padding: 6px 6px 6px 12px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-sm);
  background: var(--surface);
}

.app-file__doc {
  flex: 0 0 auto;
  color: var(--brand);
}

.app-file__name {
  flex: 1 1 auto;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 14px;
  color: var(--ink);
}

.app-file__size {
  flex: 0 0 auto;
  font-size: 13px;
  color: var(--ink-3);
  font-variant-numeric: tabular-nums;
}

.app-file__kind {
  flex: 0 0 auto;
  padding: 2px 6px;
  border-radius: var(--radius-pill);
  background: #eef0f3;
  color: var(--ink-2);
  font-size: 11px;
  line-height: 1.4;
}
</style>
