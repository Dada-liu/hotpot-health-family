<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { ApiError } from "@/api/client";
import { listMembers } from "@/api/members";
import {
  actOnOccurrence,
  createReminder,
  deleteReminder,
  listNotifications,
  listReminders,
  patchReminder,
} from "@/api/reminders";
import type {
  Member,
  NotificationItem,
  Reminder,
  ReminderCreate,
} from "@/api/types";
import { useSessionStore } from "@/stores/session";
import { KIND_LABEL, describeRrule, dueText } from "@/utils/reminders";
import ConfirmActionDialog from "@/components/ConfirmActionDialog.vue";
import EmptyState from "@/components/EmptyState.vue";
import ReminderFormDialog from "@/components/ReminderFormDialog.vue";
import SkeletonRows from "@/components/skeletons/SkeletonRows.vue";

const session = useSessionStore();

const members = ref<Member[]>([]);
const reminders = ref<Reminder[]>([]);
const feed = ref<NotificationItem[]>([]);
const loading = ref(true);
const loadError = ref("");
const actionError = ref("");

const formOpen = ref(false);
const saving = ref(false);
const saveError = ref("");

const deleteTarget = ref<Reminder | null>(null);
const deleting = ref(false);
const deleteError = ref("");

const memberName = computed(() => {
  const map = new Map(members.value.map((item) => [item.id, item.name]));
  return (id: string) => map.get(id) ?? "成员";
});

const activeReminders = computed(() => reminders.value.filter((item) => item.status !== "ended"));
const pendingItems = computed(() => feed.value.filter((item) => item.status !== "done"));

async function load() {
  loading.value = true;
  loadError.value = "";
  try {
    const [memberList, reminderList, notificationFeed] = await Promise.all([
      listMembers(),
      listReminders(),
      listNotifications(false),
    ]);
    members.value = memberList;
    reminders.value = reminderList;
    feed.value = notificationFeed.items;
  } catch (err) {
    loadError.value = err instanceof ApiError ? err.message : "提醒没有加载出来，请稍后重试";
  } finally {
    loading.value = false;
  }
}

function openForm() {
  saveError.value = "";
  formOpen.value = true;
}

async function save(payload: ReminderCreate) {
  saving.value = true;
  saveError.value = "";
  try {
    const created = await createReminder(payload);
    reminders.value = [created, ...reminders.value];
    formOpen.value = false;
    window.dispatchEvent(new Event("fhk:reminders-changed"));
  } catch (err) {
    saveError.value = err instanceof ApiError ? err.message : "保存失败，检查时间与频率后重试";
  } finally {
    saving.value = false;
  }
}

async function act(item: NotificationItem, action: "done" | "skip" | "snooze") {
  actionError.value = "";
  try {
    const updated = await actOnOccurrence(item.occurrence_id, action, 60);
    feed.value = feed.value.map((entry) =>
      entry.occurrence_id === updated.occurrence_id ? updated : entry,
    );
    window.dispatchEvent(new Event("fhk:reminders-changed"));
  } catch (err) {
    actionError.value = err instanceof ApiError ? err.message : "操作失败，请重试";
  }
}

async function toggle(reminder: Reminder) {
  actionError.value = "";
  try {
    const next = reminder.status === "active" ? "paused" : "active";
    const updated = await patchReminder(reminder.id, { status: next });
    reminders.value = reminders.value.map((item) => (item.id === updated.id ? updated : item));
    window.dispatchEvent(new Event("fhk:reminders-changed"));
  } catch (err) {
    actionError.value = err instanceof ApiError ? err.message : "状态没有改成功，请重试";
  }
}

async function confirmDelete() {
  const target = deleteTarget.value;
  if (!target) return;
  deleting.value = true;
  deleteError.value = "";
  try {
    await deleteReminder(target.id);
    reminders.value = reminders.value.filter((item) => item.id !== target.id);
    deleteTarget.value = null;
    window.dispatchEvent(new Event("fhk:reminders-changed"));
  } catch (err) {
    deleteError.value = err instanceof ApiError ? err.message : "删除失败，请稍后重试";
  } finally {
    deleting.value = false;
  }
}

let timer: number | undefined;

onMounted(async () => {
  await load();
  timer = window.setInterval(async () => {
    try {
      const next = await listNotifications(true);
      feed.value = next.items;
    } catch {
      // 轮询失败不打扰用户，下一次继续
    }
  }, 60_000);
});

onBeforeUnmount(() => {
  if (timer) window.clearInterval(timer);
});
</script>

<template>
  <div class="page-shell">
    <div class="page-head">
      <div>
        <h1>提醒</h1>
        <p class="page-head__desc">
          用药、复诊、检查都可以设成固定节奏。到点后在这里和顶部铃铛里出现，处理完就消失。
        </p>
      </div>
      <div v-if="!session.isViewer" class="page-head__actions">
        <button class="btn btn--primary" type="button" @click="openForm">新建提醒</button>
      </div>
    </div>

    <div v-if="loadError" class="alert alert--error" role="alert">
      <span class="alert__icon" aria-hidden="true">!</span>
      <div class="alert__body">
        <p>{{ loadError }}</p>
        <div class="alert__action">
          <button class="btn btn--sm" type="button" @click="load">重试</button>
        </div>
      </div>
    </div>

    <template v-else-if="loading">
      <section class="stack">
        <div class="section-head">
          <h2>现在要处理</h2>
        </div>
        <SkeletonRows :rows="1" :row-height="64" actions />
      </section>

      <section class="stack" style="margin-top: 24px">
        <div class="section-head">
          <h2>提醒规则</h2>
        </div>
        <SkeletonRows :rows="3" :row-height="64" actions />
      </section>
    </template>

    <template v-else>
      <div v-if="actionError" class="alert alert--error alert--spaced" role="alert">
        <span class="alert__icon" aria-hidden="true">!</span>
        <div class="alert__body">{{ actionError }}</div>
      </div>

      <section class="stack">
        <div class="section-head">
          <h2>现在要处理</h2>
          <span class="result-panel__count">{{ pendingItems.length }}</span>
        </div>

        <EmptyState
          v-if="pendingItems.length === 0"
          title="没有到点的提醒"
          description="设好的提醒到时间会出现在这里，也会在右上角铃铛里提示。"
        >
          <template #icon>✓</template>
        </EmptyState>

        <ul v-else class="plain-list">
          <li v-for="item in pendingItems" :key="item.occurrence_id" class="card reminder-row">
            <div class="reminder-row__main">
              <p class="reminder-row__title">
                {{ item.title }}
                <span class="badge badge--brand">{{ KIND_LABEL[item.kind] }}</span>
                <span v-if="item.status === 'missed'" class="badge badge--warn">已错过</span>
              </p>
              <p class="reminder-row__meta">
                {{ item.member_name }} · 原定 {{ dueText(item.due_at) }}
              </p>
            </div>
            <div class="reminder-row__actions">
              <button class="btn btn--primary btn--sm" type="button" @click="act(item, 'done')">
                完成
              </button>
              <button class="btn btn--sm" type="button" @click="act(item, 'snooze')">
                1 小时后
              </button>
              <button class="btn btn--ghost btn--sm" type="button" @click="act(item, 'skip')">
                跳过
              </button>
            </div>
          </li>
        </ul>
      </section>

      <section class="stack" style="margin-top: 24px">
        <div class="section-head">
          <h2>提醒规则</h2>
          <span class="result-panel__count">{{ activeReminders.length }}</span>
        </div>

        <EmptyState
          v-if="activeReminders.length === 0"
          title="还没有设置提醒"
          description="可以从一次复诊、一盒药开始。设好后每次到点都会提示，不需要记在脑子里。"
        >
          <button
            v-if="!session.isViewer"
            class="btn btn--primary"
            type="button"
            @click="openForm"
          >
            新建第一条提醒
          </button>
        </EmptyState>

        <ul v-else class="plain-list">
          <li v-for="reminder in activeReminders" :key="reminder.id" class="card reminder-row">
            <div class="reminder-row__main">
              <p class="reminder-row__title">
                {{ reminder.title }}
                <span class="badge badge--neutral">{{ KIND_LABEL[reminder.kind] }}</span>
                <span v-if="reminder.status === 'paused'" class="badge badge--warn">已暂停</span>
              </p>
              <p class="reminder-row__meta">
                {{ memberName(reminder.member_id) }} · {{ describeRrule(reminder.rrule) }}
                <template v-if="reminder.next_due.length">
                  · 下次 {{ dueText(reminder.next_due[0]) }}
                </template>
              </p>
              <p v-if="reminder.detail" class="reminder-row__detail">{{ reminder.detail }}</p>
            </div>
            <div v-if="!session.isViewer" class="reminder-row__actions">
              <button class="btn btn--sm" type="button" @click="toggle(reminder)">
                {{ reminder.status === "active" ? "暂停" : "恢复" }}
              </button>
              <button
                class="btn btn--quiet-danger btn--sm"
                type="button"
                @click="deleteTarget = reminder"
              >
                删除
              </button>
            </div>
          </li>
        </ul>
      </section>
    </template>

    <ReminderFormDialog
      :open="formOpen"
      :busy="saving"
      :error="saveError"
      :members="members"
      @close="formOpen = false"
      @submit="save"
    />

    <ConfirmActionDialog
      :open="Boolean(deleteTarget)"
      title="删除这条提醒？"
      description="删除后不会再产生新的提醒，已经出现的也会一并清掉。"
      confirm-label="删除提醒"
      :busy="deleting"
      :error="deleteError"
      @close="deleteTarget = null"
      @confirm="confirmDelete"
    />
  </div>
</template>
