<script setup lang="ts">
withDefaults(defineProps<{ lines?: number; footer?: boolean; minHeight?: number }>(), {
  lines: 2,
  footer: false,
  minHeight: 0,
});
</script>

<template>
  <div
    class="skeleton-card skeleton-root"
    :style="minHeight ? { minHeight: `${minHeight}px` } : undefined"
    aria-busy="true"
  >
    <span class="visually-hidden">正在加载…</span>
    <span class="skeleton skeleton-card__title"></span>
    <span
      v-for="i in lines"
      :key="i"
      class="skeleton skeleton-card__line"
      :style="{ width: i === lines ? '55%' : '88%' }"
    ></span>
    <span v-if="footer" class="skeleton-card__footer">
      <span class="skeleton skeleton-card__btn"></span>
      <span class="skeleton skeleton-card__btn"></span>
    </span>
  </div>
</template>

<style scoped>
.skeleton-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 20px;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-card);
}

.skeleton-card__title {
  width: 45%;
  height: 20px;
  border-radius: var(--radius-sm);
}

.skeleton-card__line {
  height: 14px;
  border-radius: var(--radius-sm);
}

.skeleton-card__footer {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: auto;
}

.skeleton-card__btn {
  width: 76px;
  height: 36px;
  border-radius: var(--radius-sm);
}
</style>
