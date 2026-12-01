<script setup lang="ts">
import { computed, ref, watch } from "vue";
import AppDialog from "@/components/AppDialog.vue";
import type { Member, ReminderCreate, ReminderKind } from "@/api/types";
import { toLocalInput } from "@/utils/reminders";

const props = defineProps<{
  open: boolean;
  busy: boolean;
  error: string;
  members: Member[];
}>();

const emit = defineEmits<{
  close: [];
  submit: [payload: ReminderCreate];
}>();

const KINDS: { value: ReminderKind; label: string }[] = [
  { value: "medication", label: "用药" },
  { value: "followup", label: "复诊" },
  { value: "exam", label: "检查" },
  { value: "vaccine", label: "疫苗" },
  { value: "custom", label: "其他" },
];

const FREQS = [
  { value: "DAILY", label: "每天" },
  { value: "WEEKLY", label: "每周" },
  { value: "MONTHLY", label: "每月" },
];

function defaultStart(): string {
  const date = new Date();
  date.setMinutes(date.getMinutes() + 30 - (date.getMinutes() % 5), 0, 0);
  return toLocalInput(date);
}

function emptyForm() {
  return {
    member_id: props.members[0]?.id ?? "",
    kind: "medication" as ReminderKind,
    title: "",
    detail: "",
    freq: "DAILY",
    interval: 1,
    count: 30,
    start: defaultStart(),
  };
}

const form = ref(emptyForm());
const touched = ref(false);

watch(
  () => props.open,
  (open) => {
    if (open) {
      form.value = emptyForm();
      touched.value = false;
    }
  },
);

const titleError = computed(() => (touched.value && !form.value.title.trim() ? "写一句提醒内容" : ""));
const memberError = computed(() =>
  touched.value && !form.value.member_id ? "先选一位成员" : "",
);

const preview = computed(() => {
  const freq = FREQS.find((item) => item.value === form.value.freq)?.label ?? "";
  const interval = form.value.interval > 1 ? `${form.value.interval} ` : "";
  return `${interval ? `每 ${interval}` : freq}一次，共 ${form.value.count} 次，从 ${form.value.start.replace(
    "T",
    " ",
  )} 开始`;
});

function submit() {
  touched.value = true;
  if (titleError.value || memberError.value || !form.value.start) return;
  const dtstart = new Date(form.value.start);
  if (Number.isNaN(dtstart.getTime())) return;
  const rrule = `FREQ=${form.value.freq};INTERVAL=${form.value.interval};COUNT=${form.value.count}`;
  emit("submit", {
    member_id: form.value.member_id,
    kind: form.value.kind,
    title: form.value.title.trim(),
    detail: form.value.detail.trim() || null,
    rrule,
    dtstart: dtstart.toISOString(),
    timezone: "Asia/Shanghai",
  });
}
</script>

<template>
  <AppDialog
    :open="open"
    title="新建提醒"
    description="按固定节奏提醒用药、复诊或检查；到点会出现在顶部铃铛里。"
    @close="emit('close')"
  >
    <form id="reminder-form" class="form-grid" @submit.prevent="submit">
      <label class="field">
        <span class="field__label">提醒谁</span>
        <select v-model="form.member_id" class="input" :aria-invalid="Boolean(memberError)">
          <option v-for="member in members" :key="member.id" :value="member.id">
            {{ member.name }}
          </option>
        </select>
        <span v-if="memberError" class="field__error">{{ memberError }}</span>
      </label>

      <label class="field">
        <span class="field__label">类型</span>
        <select v-model="form.kind" class="input">
          <option v-for="item in KINDS" :key="item.value" :value="item.value">
            {{ item.label }}
          </option>
        </select>
      </label>

      <label class="field span-2">
        <span class="field__label">提醒内容</span>
        <input
          v-model="form.title"
          class="input"
          maxlength="120"
          placeholder="例如：晚饭后吃降压药"
          :aria-invalid="Boolean(titleError)"
        />
        <span v-if="titleError" class="field__error">{{ titleError }}</span>
      </label>

      <label class="field span-2">
        <span class="field__label">备注 <span class="opt">可选</span></span>
        <input v-model="form.detail" class="input" maxlength="1000" placeholder="剂量、科室或注意事项" />
      </label>

      <label class="field">
        <span class="field__label">频率</span>
        <select v-model="form.freq" class="input">
          <option v-for="item in FREQS" :key="item.value" :value="item.value">
            {{ item.label }}
          </option>
        </select>
      </label>

      <label class="field">
        <span class="field__label">每隔几次</span>
        <input v-model.number="form.interval" class="input" type="number" min="1" max="12" />
        <span class="field__hint">1 表示每次都提醒；2 表示隔一次</span>
      </label>

      <label class="field">
        <span class="field__label">第一次时间</span>
        <input v-model="form.start" class="input" type="datetime-local" />
      </label>

      <label class="field">
        <span class="field__label">一共提醒几次</span>
        <input v-model.number="form.count" class="input" type="number" min="1" max="365" />
      </label>

      <p class="tiny span-2">{{ preview }}</p>
    </form>

    <template #footer>
      <p v-if="error" class="field__error" style="margin-right: auto">{{ error }}</p>
      <button class="btn" type="button" :disabled="busy" @click="emit('close')">取消</button>
      <button class="btn btn--primary" type="submit" form="reminder-form" :disabled="busy">
        {{ busy ? "保存中…" : "保存提醒" }}
      </button>
    </template>
  </AppDialog>
</template>
