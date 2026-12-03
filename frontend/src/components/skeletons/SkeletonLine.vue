<script setup lang="ts">
withDefaults(defineProps<{ width?: string; height?: number }>(), {
  width: "100%",
  height: 14,
});
</script>

<template>
  <span
    class="skeleton skeleton-line"
    :style="{ width, height: `${height}px` }"
    aria-hidden="true"
  ></span>
</template>

<style scoped>
.skeleton-line {
  display: inline-block;
  border-radius: var(--radius-sm);
}
</style>
