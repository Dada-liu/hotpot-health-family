<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { ApiError, request } from "@/api/client";
import { updateMember } from "@/api/members";
import type { Member, MemberCreate } from "@/api/types";
import { useSessionStore } from "@/stores/session";
import { ageLabel, initial, sexLabel } from "@/utils/format";
import { canEditMember } from "@/utils/permissions";
import ConfirmDeleteDialog from "@/components/ConfirmDeleteDialog.vue";
import EmptyState from "@/components/EmptyState.vue";
import MemberFormDialog from "@/components/MemberFormDialog.vue";
import SkeletonLine from "@/components/skeletons/SkeletonLine.vue";

const session = useSessionStore();

const members = ref<Member[]>([]);
const loading = ref(true);
const loadError = ref("");

const formOpen = ref(false);
const editingMember = ref<Member | null>(null);
const saving = ref(false);
const formError = ref("");

const deleteTarget = ref<Member | null>(null);
const deleting = ref(false);
const deleteError = ref("");

const countText = computed(() =>
  members.value.length === 0 ? "" : `共 ${members.value.length} 位成员`,
);

async function load() {
  loading.value = true;
  loadError.value = "";
  try {
    members.value = await request<Member[]>("/members");
  } catch (err) {
    loadError.value = err instanceof ApiError ? err.message : "加载失败，请检查网络后重试";
  } finally {
    loading.value = false;
  }
}

function canEdit(member: Member): boolean {
  return canEditMember(session.user, member);
}

function openForm() {
  editingMember.value = null;
  formError.value = "";
  formOpen.value = true;
}

function openEdit(member: Member) {
  editingMember.value = member;
  formError.value = "";
  formOpen.value = true;
}

async function save(payload: MemberCreate) {
  saving.value = true;
  formError.value = "";
  try {
    if (editingMember.value) {
      const updated = await updateMember(editingMember.value.id, payload);
      members.value = members.value.map((item) => (item.id === updated.id ? updated : item));
    } else {
      const created = await request<Member>("/members", { method: "POST", json: payload });
      members.value = [...members.value, created];
    }
    formOpen.value = false;
    editingMember.value = null;
  } catch (err) {
    formError.value = err instanceof ApiError ? err.message : "保存失败，检查网络后重试";
  } finally {
    saving.value = false;
  }
}

function askDelete(member: Member) {
  deleteError.value = "";
  deleteTarget.value = member;
}

async function confirmDelete() {
  const target = deleteTarget.value;
  if (!target) return;
  deleting.value = true;
  deleteError.value = "";
  try {
    await request<void>(
      `/members/${target.id}?confirm_name=${encodeURIComponent(target.name)}`,
      { method: "DELETE" },
    );
    members.value = members.value.filter((item) => item.id !== target.id);
    deleteTarget.value = null;
  } catch (err) {
    deleteError.value = err instanceof ApiError ? err.message : "删除失败，请稍后重试";
  } finally {
    deleting.value = false;
  }
}

onMounted(load);
</script>

<template>
  <div class="page-shell">
    <div class="page-head">
      <div>
        <h1>家庭成员</h1>
        <p class="page-head__desc">
          每份报告都要归属到某位成员。删除成员会移除其全部档案与报告，且无法恢复。
        </p>
      </div>
      <div v-if="session.isOwner" class="page-head__actions">
        <button class="btn btn--primary" type="button" @click="openForm">添加成员</button>
      </div>
    </div>

    <div v-if="loadError" class="alert alert--error" role="alert">
      <span class="alert__icon" aria-hidden="true">!</span>
      <div class="alert__body">
        <p>成员列表没有加载出来：{{ loadError }}</p>
        <div class="alert__action">
          <button class="btn btn--sm" type="button" @click="load">重试</button>
        </div>
      </div>
    </div>

    <template v-else-if="loading">
      <p class="tiny" style="margin-bottom: 12px"><SkeletonLine width="88px" /></p>
      <ul class="member-grid skeleton-root" aria-busy="true" style="list-style: none; margin: 0; padding: 0">
        <li class="visually-hidden">正在加载…</li>
        <li v-for="index in 3" :key="index" class="card member-card">
          <div class="member-card__top">
            <span class="skeleton" style="width: 44px; height: 44px; border-radius: 50%"></span>
            <div style="flex: 1; display: grid; gap: 8px">
              <SkeletonLine width="42%" :height="17" />
              <SkeletonLine width="64px" :height="22" />
            </div>
          </div>
          <SkeletonLine width="55%" />
          <SkeletonLine width="72%" />
          <div class="member-card__foot">
            <span class="skeleton" style="width: 76px; height: 36px; border-radius: 8px"></span>
            <span class="skeleton" style="width: 76px; height: 36px; border-radius: 8px"></span>
          </div>
        </li>
      </ul>
    </template>

    <EmptyState
      v-else-if="members.length === 0"
      title="还没有家庭成员"
      description="先添加一位成员，再把体检报告、病历或检查单导入他/她的档案。"
    >
      <template #icon>＋</template>
      <button v-if="session.isOwner" class="btn btn--primary" type="button" @click="openForm">
        添加第一位成员
      </button>
      <p v-else class="tiny">当前账号是只读成员，请联系家庭管理员添加。</p>
    </EmptyState>

    <template v-else>
      <p class="tiny" style="margin-bottom: 12px">{{ countText }}</p>
      <ul class="member-grid" style="list-style: none; margin: 0; padding: 0">
        <li v-for="member in members" :key="member.id" class="card member-card">
          <div class="member-card__top">
            <span class="avatar" aria-hidden="true">{{ initial(member.name) }}</span>
            <div style="min-width: 0">
              <p class="member-card__name">{{ member.name }}</p>
              <span class="badge badge--brand">{{ member.relation }}</span>
            </div>
          </div>

          <div class="member-card__facts">
            <span>{{ sexLabel(member.sex) }}</span>
            <span>{{ ageLabel(member.birth_date) }}</span>
            <span v-if="member.is_minor" class="badge badge--warn">未成年 · 监护人管理</span>
          </div>

          <p v-if="member.aliases.length" class="member-card__aliases">
            问起时也可能叫：{{ member.aliases.join("、") }}
          </p>

          <div class="member-card__foot">
            <RouterLink class="btn btn--sm" :to="{ name: 'member-detail', params: { id: member.id } }">
              查看档案
            </RouterLink>
            <button
              v-if="canEdit(member)"
              class="btn btn--sm"
              type="button"
              :aria-label="`编辑成员 ${member.name} 的资料`"
              @click="openEdit(member)"
            >
              编辑资料
            </button>
            <button
              v-if="session.isOwner"
              class="btn btn--quiet-danger"
              type="button"
              :aria-label="`删除成员 ${member.name}`"
              @click="askDelete(member)"
            >
              删除
            </button>
          </div>
        </li>
      </ul>
    </template>

    <MemberFormDialog
      :open="formOpen"
      :busy="saving"
      :error="formError"
      :member="editingMember"
      @close="formOpen = false"
      @submit="save"
    />

    <ConfirmDeleteDialog
      :open="Boolean(deleteTarget)"
      :name="deleteTarget?.name ?? ''"
      :busy="deleting"
      :error="deleteError"
      @close="deleteTarget = null"
      @confirm="confirmDelete"
    />
  </div>
</template>
