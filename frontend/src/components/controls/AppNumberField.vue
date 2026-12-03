<script setup lang="ts">
import { computed, ref, watch } from "vue";

const props = withDefaults(
  defineProps<{
    min?: number;
    max?: number;
    step?: number;
    disabled?: boolean;
    invalid?: boolean;
    id?: string;
    ariaLabel?: string;
  }>(),
  {
    min: undefined,
    max: undefined,
    step: 1,
    disabled: false,
    invalid: false,
    id: undefined,
    ariaLabel: undefined,
  },
);

const model = defineModel<number>({ required: true });

// 输入过程允许中间态（空、负号、小数点），失焦或回车才提交并夹取范围
const text = ref(String(model.value));
watch(model, (value) => {
  if (Number(text.value) !== value) text.value = String(value);
});

const precision = computed(() => (String(props.step).split(".")[1] ?? "").length);

function clamp(value: number): number {
  let next = value;
  if (props.min !== undefined) next = Math.max(props.min, next);
  if (props.max !== undefined) next = Math.min(props.max, next);
  return Number(next.toFixed(Math.max(precision.value, 6)));
}

function commit() {
  const parsed = Number(text.value);
  if (text.value.trim() === "" || Number.isNaN(parsed)) {
    text.value = String(model.value);
    return;
  }
  const next = clamp(parsed);
  text.value = String(next);
  if (next !== model.value) model.value = next;
}

function stepBy(direction: 1 | -1) {
  if (props.disabled) return;
  const base = Number(text.value);
  const start = text.value.trim() === "" || Number.isNaN(base) ? model.value : base;
  const next = clamp(Number((start + direction * props.step).toFixed(precision.value)));
  text.value = String(next);
  if (next !== model.value) model.value = next;
}

const minusDisabled = computed(
  () => props.disabled || (props.min !== undefined && model.value <= props.min),
);
const plusDisabled = computed(
  () => props.disabled || (props.max !== undefined && model.value >= props.max),
);
</script>

<template>
  <div class="app-number" :class="{ 'app-number--disabled': disabled }">
    <button
      type="button"
      class="app-number__step"
      aria-label="减少"
      :disabled="minusDisabled"
      @click="stepBy(-1)"
    >
      −
    </button>
    <input
      :id="id"
      v-model="text"
      class="app-number__input"
      type="text"
      inputmode="decimal"
      autocomplete="off"
      :disabled="disabled"
      :aria-label="ariaLabel"
      :aria-invalid="invalid ? 'true' : undefined"
      @blur="commit"
      @keydown.enter.prevent="commit"
    />
    <button
      type="button"
      class="app-number__step"
      aria-label="增加"
      :disabled="plusDisabled"
      @click="stepBy(1)"
    >
      ＋
    </button>
  </div>
</template>

<style scoped>
.app-number {
  display: flex;
  align-items: stretch;
  width: 100%;
  min-height: 44px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-sm);
  background: var(--surface);
  overflow: hidden;
}

.app-number:hover {
  border-color: #b9c2cc;
}

.app-number:focus-within {
  outline: 2px solid var(--brand);
  outline-offset: 2px;
}

.app-number--disabled {
  background: #f2f4f6;
}

.app-number__step {
  flex: 0 0 44px;
  border: none;
  background: transparent;
  color: var(--ink-2);
  font-size: 18px;
  line-height: 1;
  cursor: pointer;
}

.app-number__step:hover:not(:disabled) {
  background: #f2f4f6;
  color: var(--ink);
}

.app-number__step:disabled {
  color: var(--ink-3);
  opacity: 0.5;
  cursor: not-allowed;
}

.app-number__input {
  flex: 1 1 auto;
  min-width: 0;
  border: none;
  border-left: 1px solid var(--line);
  border-right: 1px solid var(--line);
  background: transparent;
  color: var(--ink);
  font: inherit;
  font-size: 15px;
  text-align: center;
  font-variant-numeric: tabular-nums;
  appearance: textfield;
}

.app-number__input:focus {
  outline: none;
}

.app-number__input:disabled {
  color: var(--ink-3);
}
</style>
