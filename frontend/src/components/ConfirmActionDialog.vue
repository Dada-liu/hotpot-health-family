<script setup lang="ts">
import { computed, ref, watch } from "vue";
import AppDialog from "@/components/AppDialog.vue";

const props = defineProps<{
  open: boolean;
  title: string;
  description: string;
  confirmLabel: string;
  busy?: boolean;
  error?: string;
  confirmText?: string;
}>();

const emit = defineEmits<{ close: []; confirm: [] }>();

const typed = ref("");
watch(
  () => props.open,
  (open) => {
    if (open) typed.value = "";
  },
);

const matched = computed(() => !props.confirmText || typed.value.trim() === props.confirmText);
</script>

<template>
  <AppDialog
    :open="open"
    :closable="!busy"
    :title="title"
    :description="description"
    @close="emit('close')"
  >
    <div v-if="error" class="alert alert--error" role="alert">
      <span class="alert__icon" aria-hidden="true">!</span>
      <div class="alert__body">{{ error }}</div>
    </div>

    <div v-if="confirmText" class="field">
      <label class="field__label" for="confirm-action">请输入「{{ confirmText }}」以确认</label>
      <input
        id="confirm-action"
        v-model="typed"
        class="input"
        autocomplete="off"
        :aria-invalid="typed.length > 0 && !matched"
      />
      <p v-if="typed.length > 0 && !matched" class="field__error">文字不一致，暂不能继续</p>
    </div>

    <template #footer>
      <button class="btn" type="button" :disabled="busy" @click="emit('close')">取消</button>
      <button
        class="btn btn--danger"
        type="button"
        :disabled="busy || !matched"
        @click="emit('confirm')"
      >
        {{ busy ? "处理中…" : confirmLabel }}
      </button>
    </template>
  </AppDialog>
</template>
