<script setup lang="ts">
import { nextTick, ref, watch } from "vue";

const props = withDefaults(
  defineProps<{
    open: boolean;
    title: string;
    description?: string;
    /** 保存中或上传中传 false：右上角关闭与 Esc 都不生效，避免操作被打断 */
    closable?: boolean;
  }>(),
  { closable: true },
);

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
  if (props.closable) emit("close");
}
</script>

<template>
  <dialog ref="el" class="dialog" @cancel="cancel" @close="emit('close')">
    <div class="dialog__head">
      <div class="dialog__titles">
        <h2>{{ title }}</h2>
        <p v-if="description" class="dialog__desc">{{ description }}</p>
      </div>
      <button
        class="dialog__close"
        type="button"
        aria-label="关闭对话框"
        title="关闭"
        :disabled="!closable"
        @click="emit('close')"
      >
        <span class="dialog__close-bar" aria-hidden="true"></span>
        <span class="dialog__close-bar dialog__close-bar--alt" aria-hidden="true"></span>
      </button>
    </div>
    <div class="dialog__body">
      <slot />
    </div>
    <div class="dialog__foot">
      <slot name="footer" />
    </div>
  </dialog>
</template>
