<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { RouterLink, useRoute } from "vue-router";
import { ApiError } from "@/api/client";
import { getMemberOverview, listMembers, updateMember } from "@/api/members";
import type { Member, MemberCreate, MemberOverview } from "@/api/types";
import { useSessionStore } from "@/stores/session";
import { ageLabel, sexLabel } from "@/utils/format";
import { canEditMember } from "@/utils/permissions";
import { DOC_TYPE_LABEL } from "@/utils/documents";
import EmptyState from "@/components/EmptyState.vue";
import MemberFormDialog from "@/components/MemberFormDialog.vue";
import TrendChart from "@/components/TrendChart.vue";

const route = useRoute();
const session = useSessionStore();
const memberId = computed(() => String(route.params.id ?? ""));

const member = ref<Member | null>(null);
const overview = ref<MemberOverview | null>(null);
const loading = ref(true);
const loadError = ref("");

const editOpen = ref(false);
const saving = ref(false);
const editError = ref("");

const canEdit = computed(() => (member.value ? canEditMember(session.user, member.value) : false));

function openEdit() {
  editError.value = "";
  editOpen.value = true;
}

async function saveEdit(payload: MemberCreate) {
  if (!member.value) return;
  saving.value = true;
  editError.value = "";
  try {
    const updated = await updateMember(member.value.id, payload);
    member.value = updated;
    if (overview.value) overview.value.name = updated.name;
    editOpen.value = false;
  } catch (err) {
    editError.value = err instanceof ApiError ? err.message : "保存失败，检查网络后重试";
  } finally {
    saving.value = false;
  }
}

const FLAG_TEXT = { high: "偏高", low: "偏低", normal: "正常", unknown: "未标注" } as const;
const DOC_STATUS: Record<string, string> = {
  uploaded: "已上传",
  parsing: "解析中",
  parsed: "已解析",
  indexing: "索引中",
  indexed: "已入库",
  needs_review: "待确认",
  failed: "解析失败",
};

async function load() {
  loading.value = true;
  loadError.value = "";
  try {
    const [members, data] = await Promise.all([listMembers(), getMemberOverview(memberId.value)]);
    member.value = members.find((item) => item.id === memberId.value) ?? null;
    overview.value = data;
  } catch (err) {
    loadError.value = err instanceof ApiError ? err.message : "概览没有加载出来，请稍后重试";
  } finally {
    loading.value = false;
  }
}

watch(memberId, load);
onMounted(load);
</script>

<template>
  <div>
    <RouterLink class="back-link" to="/">← 返回成员列表</RouterLink>

    <div v-if="loadError" class="alert alert--error alert--spaced" role="alert">
      <span class="alert__icon" aria-hidden="true">!</span>
      <div class="alert__body">
        <p>{{ loadError }}</p>
        <div class="alert__action">
          <button class="btn btn--sm" type="button" @click="load">重试</button>
        </div>
      </div>
    </div>

    <div v-else-if="loading" class="card" aria-busy="true">
      <div class="skeleton skeleton--title"></div>
      <div class="skeleton skeleton--line"></div>
    </div>

    <template v-else-if="overview">
      <div class="page-head">
        <div>
          <h1>{{ overview.name }}</h1>
          <p class="page-head__desc">
            <template v-if="member">
              {{ member.relation }} · {{ sexLabel(member.sex) }} · {{ ageLabel(member.birth_date) }}
            </template>
            <template v-else>健康档案概览</template>
          </p>
        </div>
        <div class="page-head__actions">
          <button v-if="canEdit" class="btn" type="button" @click="openEdit">编辑资料</button>
          <RouterLink class="btn" :to="{ name: 'documents', query: { member: overview.member_id } }">
            看全部资料
          </RouterLink>
        </div>
      </div>

      <div class="stat-row">
        <div class="card stat">
          <span class="stat__value">{{ overview.document_count }}</span>
          <span class="stat__label">份资料</span>
        </div>
        <div class="card stat">
          <span class="stat__value">{{ overview.latest.length }}</span>
          <span class="stat__label">项指标有记录</span>
        </div>
        <div class="card stat">
          <span class="stat__value">{{ overview.pending_count }}</span>
          <span class="stat__label">条待确认</span>
        </div>
      </div>

      <EmptyState
        v-if="overview.document_count === 0"
        title="这位成员还没有资料"
        description="导入体检报告或化验单后，这里会出现最新指标、趋势和就诊记录。"
      >
        <RouterLink class="btn btn--primary" :to="{ name: 'documents' }">去导入报告</RouterLink>
      </EmptyState>

      <template v-else>
        <section class="stack" style="margin-top: 28px">
          <div class="section-head">
            <h2>最新指标</h2>
            <span class="result-panel__count">{{ overview.latest.length }}</span>
          </div>
          <div class="latest-grid">
            <RouterLink
              v-for="item in overview.latest"
              :key="`${item.analyte_name}-${item.document_id}`"
              class="card latest-card"
              :to="{
                name: 'document-detail',
                params: { id: item.document_id },
                query: { page: String(item.page_no) },
              }"
            >
              <span class="latest-card__name">{{ item.analyte_name }}</span>
              <span class="latest-card__value" :class="`latest-card__value--${item.flag}`">
                {{ item.value_text }}
                <span v-if="item.unit" class="latest-card__unit">{{ item.unit }}</span>
              </span>
              <span class="latest-card__meta">
                {{ item.measured_at ?? "日期未知" }} · {{ FLAG_TEXT[item.flag] }}
              </span>
            </RouterLink>
          </div>
        </section>

        <section v-if="overview.series.length" class="stack" style="margin-top: 32px">
          <div class="section-head">
            <h2>指标趋势</h2>
            <span class="tiny">只画有两次及以上数值的指标</span>
          </div>
          <div class="trend-grid">
            <TrendChart
              v-for="series in overview.series.filter((item) => item.points.length > 1)"
              :key="series.analyte_id"
              :series="series"
            />
          </div>
          <p v-if="overview.series.every((item) => item.points.length <= 1)" class="tiny">
            目前每项指标只有一次记录，再导入一份报告就能看到变化。
          </p>
        </section>

        <section class="stack" style="margin-top: 32px">
          <div class="section-head">
            <h2>就诊与检查记录</h2>
            <span class="result-panel__count">{{ overview.timeline.length }}</span>
          </div>
          <ol class="timeline">
            <li v-for="item in overview.timeline" :key="item.document_id" class="timeline__item">
              <span class="timeline__dot" aria-hidden="true"></span>
              <div class="timeline__body">
                <p class="timeline__title">
                  <RouterLink :to="{ name: 'document-detail', params: { id: item.document_id } }">
                    {{ DOC_TYPE_LABEL[item.doc_type] ?? item.doc_type }}
                  </RouterLink>
                  <span v-if="item.review_status === 'pending'" class="badge badge--warn">待确认</span>
                </p>
                <p class="timeline__meta">
                  {{ item.doc_date ?? "日期未知" }} · {{ item.org ?? "机构未识别" }} ·
                  {{ DOC_STATUS[item.status] ?? item.status }}
                </p>
              </div>
            </li>
          </ol>
        </section>
      </template>
    </template>

    <MemberFormDialog
      :open="editOpen"
      :busy="saving"
      :error="editError"
      :member="member"
      @close="editOpen = false"
      @submit="saveEdit"
    />
  </div>
</template>
