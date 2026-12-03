<script setup lang="ts">
withDefaults(defineProps<{ disabled?: boolean; id?: string }>(), {
  disabled: false,
  id: undefined,
});

const model = defineModel<boolean>({ default: false });
</script>

<template>
  <label class="app-check" :class="{ 'app-check--disabled': disabled }">
    <input
      :id="id"
      v-model="model"
      type="checkbox"
      class="app-check__input"
      :disabled="disabled"
    />
    <span class="app-check__box" aria-hidden="true">
      <svg class="app-check__tick" viewBox="0 0 12 10" width="12" height="10">
        <path
          d="M1 5.2 4.2 8.4 11 1.6"
          fill="none"
          stroke="currentColor"
          stroke-width="1.8"
          stroke-linecap="round"
          stroke-linejoin="round"
        />
      </svg>
    </span>
    <span class="app-check__label"><slot /></span>
  </label>
</template>

<style scoped>
.app-check {
  position: relative;
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: 44px;
  font-size: 14px;
  color: var(--ink-2);
  cursor: pointer;
}

.app-check--disabled {
  cursor: not-allowed;
  opacity: 0.6;
}

/* 原生 input 仅承担可访问性（键盘/读屏），视觉完全由 __box 绘制 */
.app-check__input {
  position: absolute;
  left: 0;
  top: 50%;
  width: 20px;
  height: 20px;
  margin: -10px 0 0;
  opacity: 0;
  cursor: pointer;
}

.app-check__box {
  flex: 0 0 20px;
  width: 20px;
  height: 20px;
  display: grid;
  place-items: center;
  border: 1.5px solid var(--line-strong);
  border-radius: 5px;
  background: var(--surface);
  color: transparent;
  transition:
    background-color 120ms ease-out,
    border-color 120ms ease-out;
}

.app-check__input:checked + .app-check__box {
  background: var(--brand);
  border-color: var(--brand);
  color: #fff;
}

.app-check__input:focus-visible + .app-check__box {
  outline: 2px solid var(--brand);
  outline-offset: 2px;
}

.app-check__input:disabled + .app-check__box {
  background: #f2f4f6;
}

.app-check__input:disabled:checked + .app-check__box {
  background: var(--ink-3);
  border-color: var(--ink-3);
  color: #fff;
}

.app-check__label {
  min-width: 0;
}
</style>
