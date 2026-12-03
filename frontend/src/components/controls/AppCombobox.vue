<script setup lang="ts">
import { computed, nextTick, ref, useId } from "vue";
import { usePopover } from "./popover";

const props = withDefaults(
  defineProps<{
    options: string[];
    placeholder?: string;
    maxlength?: number;
    disabled?: boolean;
    invalid?: boolean;
    id?: string;
  }>(),
  { placeholder: undefined, maxlength: undefined, disabled: false, invalid: false, id: undefined },
);

const model = defineModel<string>({ default: "" });

const uid = useId();
const root = ref<HTMLElement | null>(null);
const { open, panelStyle, show, hide } = usePopover(root);
const activeIndex = ref(-1);

const filtered = computed(() => {
  const keyword = model.value.trim().toLowerCase();
  if (!keyword) return props.options;
  return props.options.filter((item) => item.toLowerCase().includes(keyword));
});

const listVisible = computed(() => open.value && filtered.value.length > 0);
const activeId = computed(() =>
  listVisible.value && activeIndex.value >= 0 ? `${uid}-opt-${activeIndex.value}` : undefined,
);

function scrollActive() {
  if (activeIndex.value < 0) return;
  root.value
    ?.querySelector(`#${CSS.escape(`${uid}-opt-${activeIndex.value}`)}`)
    ?.scrollIntoView({ block: "nearest" });
}

function showPanel() {
  activeIndex.value = -1;
  show();
}

function choose(index: number) {
  const option = filtered.value[index];
  if (option === undefined) return;
  model.value = option;
  hide();
  root.value?.querySelector<HTMLElement>("[data-popover-trigger]")?.focus();
}

function onInput() {
  activeIndex.value = -1;
  if (!open.value) show();
}

function onKeydown(event: KeyboardEvent) {
  switch (event.key) {
    case "ArrowDown":
    case "ArrowUp":
      event.preventDefault();
      if (!listVisible.value) {
        showPanel();
        return;
      }
      activeIndex.value = Math.min(
        Math.max(activeIndex.value + (event.key === "ArrowDown" ? 1 : -1), 0),
        filtered.value.length - 1,
      );
      void nextTick(scrollActive);
      break;
    case "Enter":
      if (listVisible.value && activeIndex.value >= 0) {
        event.preventDefault();
        choose(activeIndex.value);
      } else {
        hide();
      }
      break;
    case "Tab":
      hide();
      break;
  }
}
</script>

<template>
  <div ref="root" class="app-combobox">
    <input
      :id="id"
      v-model="model"
      class="input"
      type="text"
      role="combobox"
      :placeholder="placeholder"
      :maxlength="maxlength"
      :disabled="disabled"
      :aria-expanded="listVisible"
      :aria-controls="uid"
      :aria-activedescendant="activeId"
      :aria-invalid="invalid ? 'true' : undefined"
      aria-autocomplete="list"
      autocomplete="off"
      data-popover-trigger
      @input="onInput"
      @focus="showPanel"
      @click="showPanel"
      @keydown="onKeydown"
    />

    <div v-if="listVisible" class="app-combobox__panel" :style="panelStyle">
      <ul :id="uid" class="app-combobox__list" role="listbox">
        <li
          v-for="(item, index) in filtered"
          :id="`${uid}-opt-${index}`"
          :key="item"
          role="option"
          :aria-selected="item === model"
          class="app-combobox__option"
          :class="{ 'is-active': index === activeIndex }"
          @mousedown.prevent
          @click="choose(index)"
          @mousemove="activeIndex = index"
        >
          {{ item }}
        </li>
      </ul>
    </div>
  </div>
</template>

<style scoped>
.app-combobox {
  position: relative;
}

.app-combobox__panel {
  position: fixed;
  z-index: 40;
  max-height: min(232px, calc(100vh - 24px));
  overflow-y: auto;
  background: var(--surface);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-sm);
  box-shadow: var(--shadow-pop);
}

.app-combobox__list {
  margin: 0;
  padding: 4px;
  list-style: none;
}

.app-combobox__option {
  display: flex;
  align-items: center;
  min-height: 40px;
  padding: 6px 10px;
  border-radius: 6px;
  font-size: 15px;
  color: var(--ink);
  cursor: pointer;
}

.app-combobox__option.is-active {
  background: var(--brand-weak);
}

.app-combobox__option[aria-selected="true"] {
  color: var(--brand);
  font-weight: 500;
}
</style>
