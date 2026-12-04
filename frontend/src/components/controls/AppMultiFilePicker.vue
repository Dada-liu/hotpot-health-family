<script setup lang="ts">
import { computed, ref } from "vue";
import { sizeText } from "@/utils/documents";

const props = withDefaults(
  defineProps<{
    accept: string;
    maxSize?: number;
    maxFiles?: number;
    disabled?: boolean;
    typeError?: string;
    id?: string;
  }>(),
  {
    maxSize: undefined,
    maxFiles: 20,
    disabled: false,
    typeError: "不支持的文件类型，请重新选择",
    id: undefined,
  },
);

const model = defineModel<File[]>({ default: () => [] });

const inputEl = ref<HTMLInputElement | null>(null);
const dragOver = ref(false);
const error = ref("");

const canAdd = computed(() => model.value.length < props.maxFiles);
const totalSize = computed(() => model.value.reduce((sum, file) => sum + file.size, 0));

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

function addFiles(files: FileList | File[] | null | undefined) {
  if (!files || props.disabled) return;
  const incoming = Array.from(files);
  const next = [...model.value];
  for (const file of incoming) {
    if (next.length >= props.maxFiles) {
      error.value = `一次最多导入 ${props.maxFiles} 份，请分批处理`;
      break;
    }
    if (!accepts(file)) {
      error.value = props.typeError;
      continue;
    }
    if (props.maxSize !== undefined && file.size > props.maxSize) {
      error.value = `${file.name} 超过 ${sizeText(props.maxSize)} 上限，请压缩或拆分后再导入`;
      continue;
    }
    if (next.some((item) => item.name === file.name && item.size === file.size)) continue;
    next.push(file);
  }
  model.value = next;
  if (next.length > 0 && !error.value.includes("超过") && !error.value.includes("最多")) {
    error.value = "";
  }
}

function onChange(event: Event) {
  const input = event.target as HTMLInputElement;
  addFiles(input.files);
  input.value = "";
}

function onDrop(event: DragEvent) {
  dragOver.value = false;
  addFiles(event.dataTransfer?.files);
}

function remove(index: number) {
  if (props.disabled) return;
  model.value = model.value.filter((_, i) => i !== index);
  error.value = "";
}
</script>

<template>
  <div class="app-files">
    <input
      :id="id"
      ref="inputEl"
      type="file"
      multiple
      class="visually-hidden"
      :accept="accept"
      :disabled="disabled"
      tabindex="-1"
      aria-hidden="true"
      @change="onChange"
    />

    <div
      v-if="canAdd"
      class="app-files__zone"
      :class="{ 'app-files__zone--over': dragOver, 'app-files__zone--disabled': disabled }"
      @dragover.prevent="!disabled && (dragOver = true)"
      @dragleave="dragOver = false"
      @drop.prevent="onDrop"
    >
      <p class="app-files__hint">把一份或多份文件拖到这里，或</p>
      <button type="button" class="btn btn--sm" :disabled="disabled" @click="inputEl?.click()">
        选择文件
      </button>
    </div>

    <ul v-if="model.length > 0" class="app-files__list">
      <li v-for="(file, index) in model" :key="`${file.name}-${file.size}`" class="app-files__item">
        <span class="app-files__name">{{ file.name }}</span>
        <span class="app-files__size">{{ sizeText(file.size) }}</span>
        <button
          type="button"
          class="btn btn--quiet-danger btn--sm"
          :disabled="disabled"
          @click="remove(index)"
        >
          移除
        </button>
      </li>
    </ul>

    <p v-if="model.length > 0" class="field__hint">
      已选 {{ model.length }} 份，共 {{ sizeText(totalSize) }}；单份不超过 25MB。
    </p>
    <p v-if="error" class="field__error" role="alert">{{ error }}</p>
  </div>
</template>

<style scoped>
.app-files {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.app-files__zone {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  min-height: 88px;
  padding: 14px;
  border: 1.5px dashed var(--line-strong);
  border-radius: var(--radius-sm);
  background: var(--surface);
}

.app-files__zone--over {
  border-color: var(--brand);
  background: var(--brand-weak);
}

.app-files__zone--disabled {
  background: #f2f4f6;
}

.app-files__hint {
  margin: 0;
  font-size: 13px;
  color: var(--ink-3);
}

.app-files__list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.app-files__item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 6px 6px 12px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-sm);
  background: var(--surface);
}

.app-files__name {
  flex: 1 1 auto;
  min-width: 0;
  overflow: hidden;
  font-size: 13px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.app-files__size {
  flex: 0 0 auto;
  font-size: 12px;
  color: var(--ink-3);
  font-variant-numeric: tabular-nums;
}
</style>
