<script setup lang="ts">
import { computed, ref, watch } from "vue";
import AppDialog from "@/components/AppDialog.vue";

const props = defineProps<{
  open: boolean;
  name: string;
  busy: boolean;
  error: string;
}>();

const emit = defineEmits<{
  close: [];
  confirm: [];
}>();

const typed = ref("");

watch(
  () => props.open,
  (open) => {
    if (open) typed.value = "";
  },
);

const matched = computed(() => typed.value.trim() === props.name);
</script>

<template>
  <AppDialog
    :open="open"
    :closable="!busy"
    title="删除成员？"
    :description="`删除「${name}」后，该成员的档案与已导入的报告会一并移除，无法恢复。`"
    @close="emit('close')"
  >
    <div v-if="error" class="alert alert--error" role="alert">
      <span class="alert__icon" aria-hidden="true">!</span>
      <div class="alert__body">{{ error }}</div>
    </div>

    <div class="field">
      <label class="field__label" for="confirm-name">
        请输入「{{ name }}」以确认
      </label>
      <input
        id="confirm-name"
        v-model="typed"
        class="input"
        autocomplete="off"
        :aria-invalid="typed.length > 0 && !matched"
      />
      <p v-if="typed.length > 0 && !matched" class="field__error">姓名不一致，暂不能删除</p>
    </div>

    <template #footer>
      <button class="btn" type="button" :disabled="busy" @click="emit('close')">取消</button>
      <button
        class="btn btn--danger"
        type="button"
        :disabled="busy || !matched"
        @click="emit('confirm')"
      >
        {{ busy ? "删除中…" : "删除成员" }}
      </button>
    </template>
  </AppDialog>
</template>
