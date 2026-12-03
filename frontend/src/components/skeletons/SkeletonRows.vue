<script setup lang="ts">
withDefaults(
  defineProps<{
    rows?: number;
    rowHeight?: number;
    avatar?: boolean;
    actions?: boolean;
    framed?: boolean;
  }>(),
  { rows: 3, rowHeight: 64, avatar: false, actions: false, framed: true },
);
</script>

<template>
  <div class="skeleton-rows skeleton-root" aria-busy="true">
    <span class="visually-hidden">正在加载…</span>
    <div
      v-for="i in rows"
      :key="i"
      class="skeleton-rows__row"
      :class="{ 'skeleton-rows__row--framed': framed }"
      :style="{ minHeight: `${rowHeight}px` }"
    >
      <span v-if="avatar" class="skeleton skeleton-rows__avatar"></span>
      <span class="skeleton-rows__body">
        <span class="skeleton skeleton-rows__line" style="width: 52%"></span>
        <span class="skeleton skeleton-rows__line skeleton-rows__line--meta" style="width: 34%"></span>
      </span>
      <span v-if="actions" class="skeleton-rows__actions">
        <span class="skeleton skeleton-rows__btn"></span>
        <span class="skeleton skeleton-rows__btn"></span>
      </span>
    </div>
  </div>
</template>

<style scoped>
.skeleton-rows {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.skeleton-rows__row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 16px;
}

.skeleton-rows__row--framed {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
}

.skeleton-rows__row:not(.skeleton-rows__row--framed) + .skeleton-rows__row:not(.skeleton-rows__row--framed) {
  border-top: 1px solid var(--line);
}

.skeleton-rows__avatar {
  flex: 0 0 44px;
  width: 44px;
  height: 44px;
  border-radius: 50%;
}

.skeleton-rows__body {
  flex: 1 1 auto;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.skeleton-rows__line {
  height: 15px;
  border-radius: var(--radius-sm);
}

.skeleton-rows__line--meta {
  height: 12px;
}

.skeleton-rows__actions {
  flex: 0 0 auto;
  display: flex;
  gap: 8px;
}

.skeleton-rows__btn {
  width: 64px;
  height: 36px;
  border-radius: var(--radius-sm);
}
</style>
