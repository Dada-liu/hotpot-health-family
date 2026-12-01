<script setup lang="ts">
import { nextTick, ref, watch } from "vue";

const props = defineProps<{
  open: boolean;
  title: string;
  description?: string;
}>();

const emit = defineEmits<{ close: [] }>();

const el = ref<HTMLDialogElement | null>(null);

watch(
  () => props.open,
  async (open) => {
    await nextTick();
    const dialog = el.value;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  },
  { immediate: true },
);

function cancel(event: Event) {
  // Esc：交给父组件决定是否真的关闭（保存中时不关）
  event.preventDefault();
  emit("close");
}
</script>

<template>
  <dialog ref="el" class="dialog" @cancel="cancel" @close="emit('close')">
    <div class="dialog__head">
      <h2>{{ title }}</h2>
      <p v-if="description" class="dialog__desc">{{ description }}</p>
    </div>
    <div class="dialog__body">
      <slot />
    </div>
    <div class="dialog__foot">
      <slot name="footer" />
    </div>
  </dialog>
</template>
