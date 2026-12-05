<script setup lang="ts">
import { computed, ref, watch } from "vue";
import AppDialog from "@/components/AppDialog.vue";
import AppCheckbox from "@/components/controls/AppCheckbox.vue";
import AppCombobox from "@/components/controls/AppCombobox.vue";
import AppDateField from "@/components/controls/AppDateField.vue";
import AppSelect from "@/components/controls/AppSelect.vue";
import type { Member, MemberCreate } from "@/api/types";

const props = withDefaults(
  defineProps<{
    open: boolean;
    busy: boolean;
    error: string;
    member?: Member | null;
  }>(),
  { member: null },
);

const emit = defineEmits<{
  close: [];
  submit: [payload: MemberCreate];
}>();

const RELATIONS = ["本人", "父亲", "母亲", "配偶", "儿子", "女儿", "祖父", "祖母", "外祖父", "外祖母"];
const SEX_OPTIONS = [
  { value: "unknown", label: "未填" },
  { value: "male", label: "男" },
  { value: "female", label: "女" },
  { value: "other", label: "其他" },
];
const TODAY = new Date().toISOString().slice(0, 10);

function emptyForm() {
  return {
    name: "",
    relation: "本人",
    sex: "unknown",
    birth_date: "",
    aliases: "",
    is_minor: false,
    note: "",
  };
}

function fromMember(member: Member) {
  return {
    name: member.name,
    relation: member.relation,
    sex: member.sex as string,
    birth_date: member.birth_date ?? "",
    aliases: member.aliases.join("、"),
    is_minor: member.is_minor,
    note: member.note ?? "",
  };
}

const form = ref(emptyForm());
const moreEl = ref<HTMLDetailsElement | null>(null);
const touched = ref(false);

watch(
  () => props.open,
  (open) => {
    if (open) {
      form.value = props.member ? fromMember(props.member) : emptyForm();
      touched.value = false;
      if (moreEl.value) moreEl.value.open = false;
    }
  },
);

const nameError = computed(() =>
  touched.value && !form.value.name.trim() ? "请填写姓名" : "",
);
const relationError = computed(() =>
  touched.value && !form.value.relation.trim() ? "请填写关系，例如「母亲」" : "",
);
const birthError = computed(() => {
  const value = form.value.birth_date;
  if (!value) return "";
  return value > new Date().toISOString().slice(0, 10) ? "出生日期不能晚于今天" : "";
});

const canSubmit = computed(
  () =>
    form.value.name.trim().length > 0 &&
    form.value.relation.trim().length > 0 &&
    !birthError.value &&
    !props.busy,
);

function submit() {
  touched.value = true;
  if (!canSubmit.value) {
    if (birthError.value && moreEl.value) moreEl.value.open = true;
    return;
  }
  emit("submit", {
    name: form.value.name.trim(),
    relation: form.value.relation.trim(),
    sex: form.value.sex as MemberCreate["sex"],
    birth_date: form.value.birth_date || null,
    aliases: form.value.aliases
      .split(/[,，、\s]+/)
      .map((item) => item.trim())
      .filter(Boolean),
    is_minor: form.value.is_minor,
    note: form.value.note.trim() || null,
  });
}
</script>

<template>
  <AppDialog
    :open="open"
    :closable="!busy"
    :title="member ? '编辑成员' : '添加成员'"
    :description="
      member
        ? '修改成员的基本信息，保存后立即生效。'
        : '成员是档案的归属单位，之后每份报告都要选择一位成员。'
    "
    @close="emit('close')"
  >
    <form id="member-form" class="stack" novalidate @submit.prevent="submit">
      <div v-if="error" class="alert alert--error" role="alert">
        <span class="alert__icon" aria-hidden="true">!</span>
        <div class="alert__body">{{ error }}</div>
      </div>

      <div class="form-grid">
        <div class="field">
          <label class="field__label" for="member-name">
            姓名<span class="req" aria-hidden="true">*</span>
          </label>
          <input
            id="member-name"
            v-model="form.name"
            class="input"
            maxlength="60"
            autocomplete="off"
            :aria-invalid="Boolean(nameError)"
            :aria-describedby="nameError ? 'member-name-error' : undefined"
            required
          />
          <p v-if="nameError" id="member-name-error" class="field__error" role="alert">
            {{ nameError }}
          </p>
        </div>

        <div class="field">
          <label class="field__label" for="member-relation">
            关系<span class="req" aria-hidden="true">*</span>
          </label>
          <AppCombobox
            id="member-relation"
            v-model="form.relation"
            :options="RELATIONS"
            :maxlength="30"
            :invalid="Boolean(relationError)"
            :aria-describedby="relationError ? 'member-relation-error' : undefined"
          />
          <p v-if="relationError" id="member-relation-error" class="field__error" role="alert">
            {{ relationError }}
          </p>
        </div>
      </div>

      <details ref="moreEl" class="more">
        <summary>更多信息（可选）</summary>
        <div class="form-grid">
          <div class="field">
            <label class="field__label" for="member-sex">性别</label>
            <AppSelect id="member-sex" v-model="form.sex" :options="SEX_OPTIONS" />
          </div>

          <div class="field">
            <label class="field__label" for="member-birth">出生日期</label>
            <AppDateField
              id="member-birth"
              v-model="form.birth_date"
              :max="TODAY"
              start-view="month"
              placeholder="选择出生日期"
              :invalid="Boolean(birthError)"
            />
            <p v-if="birthError" class="field__error" role="alert">{{ birthError }}</p>
            <p v-else class="field__hint">用来计算年龄，不填也能用。</p>
          </div>

          <div class="field span-2">
            <label class="field__label" for="member-aliases">称呼</label>
            <input
              id="member-aliases"
              v-model="form.aliases"
              class="input"
              placeholder="我爸、老爷子"
              aria-describedby="member-aliases-hint"
            />
            <p id="member-aliases-hint" class="field__hint">
              用逗号分隔。提问时可以直接说"我爸的血糖"，系统按这些称呼识别成员。
            </p>
          </div>

          <div class="field span-2">
            <label class="field__label" for="member-note">备注</label>
            <input
              id="member-note"
              v-model="form.note"
              class="input"
              maxlength="500"
              placeholder="例如：高血压，长期服用降压药"
            />
          </div>

          <AppCheckbox v-model="form.is_minor" class="span-2">
            未满 14 周岁，由我作为监护人管理
          </AppCheckbox>
        </div>
      </details>
    </form>

    <template #footer>
      <button class="btn" type="button" :disabled="busy" @click="emit('close')">取消</button>
      <button class="btn btn--primary" type="submit" form="member-form" :disabled="!canSubmit">
        {{ busy ? "保存中…" : member ? "保存修改" : "保存成员" }}
      </button>
    </template>
  </AppDialog>
</template>
