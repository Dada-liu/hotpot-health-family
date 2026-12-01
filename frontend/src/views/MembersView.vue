<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { ApiError, request } from "@/api/client";
import type { Member } from "@/api/types";
import { useSessionStore } from "@/stores/session";

const session = useSessionStore();

const members = ref<Member[]>([]);
const loading = ref(true);
const error = ref("");
const saving = ref(false);
const formOpen = ref(false);

const form = ref({
  name: "",
  relation: "本人",
  sex: "unknown" as Member["sex"],
  birth_date: "",
  aliases: "",
  is_minor: false,
  note: "",
});

const canSave = computed(() => form.value.name.trim().length > 0 && form.value.relation.trim().length > 0);

async function load() {
  loading.value = true;
  error.value = "";
  try {
    members.value = await request<Member[]>("/members");
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : "加载失败";
  } finally {
    loading.value = false;
  }
}

async function create() {
  saving.value = true;
  error.value = "";
  try {
    const created = await request<Member>("/members", {
      method: "POST",
      json: {
        name: form.value.name.trim(),
        relation: form.value.relation.trim(),
        sex: form.value.sex,
        birth_date: form.value.birth_date || null,
        aliases: form.value.aliases
          .split(/[,，\s]+/)
          .map((item) => item.trim())
          .filter(Boolean),
        is_minor: form.value.is_minor,
        note: form.value.note || null,
      },
    });
    members.value = [...members.value, created];
    form.value = {
      name: "",
      relation: "本人",
      sex: "unknown",
      birth_date: "",
      aliases: "",
      is_minor: false,
      note: "",
    };
    formOpen.value = false;
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : "保存失败";
  } finally {
    saving.value = false;
  }
}

async function remove(member: Member) {
  const typed = window.prompt(`删除会移除该成员的全部档案。请输入「${member.name}」确认：`);
  if (typed === null) return;
  if (typed.trim() !== member.name) {
    error.value = "姓名不匹配，未删除";
    return;
  }
  try {
    await request<void>(`/members/${member.id}?confirm_name=${encodeURIComponent(member.name)}`, {
      method: "DELETE",
    });
    members.value = members.value.filter((item) => item.id !== member.id);
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : "删除失败";
  }
}

onMounted(load);
</script>

<template>
  <div class="stack">
    <div style="display: flex; justify-content: space-between; align-items: flex-end">
      <div>
        <h1>家庭成员</h1>
        <p class="muted">每份报告都会归属到某位成员；删除成员会移除其全部档案。</p>
      </div>
      <button v-if="session.isOwner" class="primary" type="button" @click="formOpen = !formOpen">
        {{ formOpen ? "收起" : "新增成员" }}
      </button>
    </div>

    <p v-if="error" class="error" role="alert">{{ error }}</p>

    <form v-if="formOpen" class="card stack" @submit.prevent="create">
      <h2>新增成员</h2>
      <div class="row">
        <div>
          <label for="name">姓名</label>
          <input id="name" v-model="form.name" required maxlength="60" />
        </div>
        <div>
          <label for="relation">关系</label>
          <input id="relation" v-model="form.relation" required maxlength="30" />
        </div>
        <div>
          <label for="sex">性别</label>
          <select id="sex" v-model="form.sex">
            <option value="unknown">未填</option>
            <option value="male">男</option>
            <option value="female">女</option>
            <option value="other">其他</option>
          </select>
        </div>
        <div>
          <label for="birth">出生日期</label>
          <input id="birth" v-model="form.birth_date" type="date" />
        </div>
      </div>
      <div>
        <label for="aliases">称呼（用逗号分隔，用于问答识别，如「我爸」）</label>
        <input id="aliases" v-model="form.aliases" placeholder="我爸, 老爷子" />
      </div>
      <div>
        <label for="note">备注（可选）</label>
        <input id="note" v-model="form.note" maxlength="500" />
      </div>
      <label style="display: flex; gap: 8px; align-items: center; color: var(--ink)">
        <input v-model="form.is_minor" type="checkbox" style="width: auto" />
        未满 14 周岁，由我作为监护人管理
      </label>
      <div>
        <button class="primary" type="submit" :disabled="saving || !canSave">
          {{ saving ? "保存中…" : "保存" }}
        </button>
      </div>
    </form>

    <section class="card">
      <p v-if="loading" class="muted">加载中…</p>
      <template v-else-if="members.length === 0">
        <p>还没有成员。</p>
        <p class="muted">先添加一位成员，再导入他/她的体检报告或病历。</p>
      </template>
      <table v-else>
        <thead>
          <tr>
            <th>姓名</th>
            <th>关系</th>
            <th>称呼</th>
            <th>出生日期</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="member in members" :key="member.id">
            <td>{{ member.name }}</td>
            <td>{{ member.relation }}</td>
            <td class="muted">{{ member.aliases.join("、") || "—" }}</td>
            <td class="muted">{{ member.birth_date || "—" }}</td>
            <td style="text-align: right">
              <button
                v-if="session.isOwner"
                class="danger"
                type="button"
                @click="remove(member)"
              >
                删除
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </section>
  </div>
</template>
