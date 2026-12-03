<script setup lang="ts">
import { computed, nextTick, ref, useId } from "vue";
import { usePopover } from "./popover";

export interface AppSelectOption {
  value: string;
  label: string;
}

const props = withDefaults(
  defineProps<{
    options: AppSelectOption[];
    placeholder?: string;
    disabled?: boolean;
    invalid?: boolean;
    id?: string;
  }>(),
  { placeholder: "请选择", disabled: false, invalid: false, id: undefined },
);

const model = defineModel<string>({ default: "" });

const uid = useId();
const root = ref<HTMLElement | null>(null);
const { open, panelStyle, show, hide } = usePopover(root);

const selected = computed(() => props.options.find((item) => item.value === model.value));
const activeIndex = ref(-1);
const activeId = computed(() =>
  open.value && activeIndex.value >= 0 ? `${uid}-opt-${activeIndex.value}` : undefined,
);

function scrollActive() {
  if (activeIndex.value < 0) return;
  root.value
    ?.querySelector(`#${CSS.escape(`${uid}-opt-${activeIndex.value}`)}`)
    ?.scrollIntoView({ block: "nearest" });
}

function showPanel() {
  const current = props.options.findIndex((item) => item.value === model.value);
  activeIndex.value = current >= 0 ? current : props.options.length > 0 ? 0 : -1;
  show();
  void nextTick(scrollActive);
}

function choose(index: number) {
  const option = props.options[index];
  if (!option) return;
  model.value = option.value;
  hide();
  root.value?.querySelector<HTMLElement>("[data-popover-trigger]")?.focus();
}

function move(delta: number) {
  if (props.options.length === 0) return;
  const next = activeIndex.value + delta;
  activeIndex.value = Math.min(Math.max(next, 0), props.options.length - 1);
  scrollActive();
}

function onTriggerClick() {
  if (props.disabled) return;
  if (open.value) {
    hide();
    return;
  }
  showPanel();
}

function onKeydown(event: KeyboardEvent) {
  switch (event.key) {
    case "ArrowDown":
    case "ArrowUp":
      event.preventDefault();
      if (!open.value) showPanel();
      else move(event.key === "ArrowDown" ? 1 : -1);
      break;
    case "Enter":
    case " ":
      event.preventDefault();
      if (!open.value) showPanel();
      else choose(activeIndex.value);
      break;
    case "Home":
      if (open.value) {
        event.preventDefault();
        activeIndex.value = 0;
        scrollActive();
      }
      break;
    case "End":
      if (open.value) {
        event.preventDefault();
        activeIndex.value = props.options.length - 1;
        scrollActive();
      }
      break;
    case "Tab":
      hide();
      break;
  }
}
</script>

<template>
  <div ref="root" class="app-select">
    <button
      :id="id"
      type="button"
      class="input app-select__trigger"
      :disabled="disabled"
      aria-haspopup="listbox"
      :aria-expanded="open"
      :aria-invalid="invalid ? 'true' : undefined"
      :aria-activedescendant="activeId"
      data-popover-trigger
      @click="onTriggerClick"
      @keydown="onKeydown"
    >
      <span
        class="app-select__value"
        :class="{ 'app-select__value--placeholder': !selected }"
      >
        {{ selected?.label ?? placeholder }}
      </span>
      <svg
        class="app-select__chevron"
        :class="{ 'app-select__chevron--open': open }"
        viewBox="0 0 12 8"
        width="12"
        height="8"
        aria-hidden="true"
      >
        <path d="M1 1.5 6 6.5 11 1.5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" />
      </svg>
    </button>

    <div v-if="open" class="app-select__panel" :style="panelStyle">
      <ul :id="uid" class="app-select__list" role="listbox">
        <li v-if="options.length === 0" class="app-select__empty">暂无可选项</li>
        <li
          v-for="(item, index) in options"
          :id="`${uid}-opt-${index}`"
          :key="item.value"
          role="option"
          :aria-selected="item.value === model"
          class="app-select__option"
          :class="{ 'is-active': index === activeIndex }"
          @mousedown.prevent
          @click="choose(index)"
          @mousemove="activeIndex = index"
        >
          <span class="app-select__option-label">{{ item.label }}</span>
          <svg
            v-if="item.value === model"
            class="app-select__tick"
            viewBox="0 0 12 10"
            width="12"
            height="10"
            aria-hidden="true"
          >
            <path d="M1 5.2 4.2 8.4 11 1.6" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" />
          </svg>
        </li>
      </ul>
    </div>
  </div>
</template>

<style scoped>
.app-select {
  position: relative;
}

.app-select__trigger {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  cursor: pointer;
  text-align: left;
}

.app-select__trigger:disabled {
  cursor: not-allowed;
}

.app-select__value {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.app-select__value--placeholder {
  color: var(--ink-3);
}

.app-select__chevron {
  flex: 0 0 auto;
  color: var(--ink-3);
  transition: transform 140ms ease-out;
}

.app-select__chevron--open {
  transform: rotate(180deg);
}

.app-select__panel {
  position: fixed;
  z-index: 40;
  max-height: min(264px, calc(100vh - 24px));
  overflow-y: auto;
  background: var(--surface);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-sm);
  box-shadow: var(--shadow-pop);
}

.app-select__list {
  margin: 0;
  padding: 4px;
  list-style: none;
}

.app-select__option {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  min-height: 40px;
  padding: 6px 10px;
  border-radius: 6px;
  font-size: 15px;
  color: var(--ink);
  cursor: pointer;
}

.app-select__option.is-active {
  background: var(--brand-weak);
}

.app-select__option[aria-selected="true"] {
  color: var(--brand);
  font-weight: 500;
}

.app-select__option-label {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.app-select__tick {
  flex: 0 0 auto;
  color: var(--brand);
}

.app-select__empty {
  padding: 12px;
  font-size: 14px;
  color: var(--ink-3);
  text-align: center;
}
</style>
