<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { ApiError, request } from "@/api/client";
import {
  confirmDocument,
  deleteDocument,
  documentPageUrl,
  getDocument,
  patchResult,
} from "@/api/documents";
import type { DocumentDetail, LabResult, Member } from "@/api/types";
import AppDialog from "@/components/AppDialog.vue";
import ConfirmActionDialog from "@/components/ConfirmActionDialog.vue";
import PageViewer from "@/components/PageViewer.vue";
import SkeletonLine from "@/components/skeletons/SkeletonLine.vue";
import SkeletonRows from "@/components/skeletons/SkeletonRows.vue";
import { useSessionStore } from "@/stores/session";
import { DOC_TYPE_LABEL, FLAG_LABEL, sizeText, statusOf, titleOf } from "@/utils/documents";

const props = defineProps<{ id: string }>();

const route = useRoute();
const router = useRouter();
const session = useSessionStore();

const documentId = computed(() => props.id);
const detail = ref<DocumentDetail | null>(null);
const members = ref<Member[]>([]);
const loading = ref(true);
const loadError = ref("");

const page = ref(1);
const totalPages = ref(1);
const activeResultId = ref<string | null>(null);
const deepBox = ref<{ id: string; bbox: number[] } | null>(null);

const confirming = ref(false);
const confirmError = ref("");
const deleteOpen = ref(false);
const deleting = ref(false);
const deleteError = ref("");

const editing = ref<LabResult | null>(null);
const editForm = ref({ analyte_name: "", value_text: "", unit: "", ref_low: "", ref_high: "" });
const saving = ref(false);
const editError = ref("");
const rowBusyId = ref("");
const rowError = ref("");

const canWrite = computed(() => session.user?.role !== "viewer");
const doc = computed(() => detail.value?.document ?? null);
const results = computed(() => detail.value?.results ?? []);
const pendingCount = computed(() => detail.value?.pending_count ?? 0);
const memberName = computed(() => {
  const id = doc.value?.member_id;
  return members.value.find((item) => item.id === id)?.name ?? "成员";
});

const currentPage = computed(() =>
  detail.value?.pages.find((item) => item.page_no === page.value),
);
const pageWidth = computed(() => currentPage.value?.width_pt ?? 595);
const pageHeight = computed(() => currentPage.value?.height_pt ?? 842);

const pageBoxes = computed(() => {
  const boxes = results.value
    .filter((item) => item.page_no === page.value && item.bbox)
    .map((item) => ({ id: item.id, bbox: item.bbox as number[], label: item.analyte_name }));
  if (deepBox.value && page.value === Number(route.query.page ?? 0)) {
    boxes.push({ ...deepBox.value, label: "引用位置" });
  }
  return boxes;
});

function resetView() {
  detail.value = null;
  loading.value = true;
  loadError.value = "";
  page.value = 1;
  totalPages.value = 1;
  activeResultId.value = null;
  deepBox.value = null;
  deleteOpen.value = false;
  editing.value = null;
  rowError.value = "";
  confirmError.value = "";
}

async function load() {
  loading.value = true;
  loadError.value = "";
  try {
    const [data, memberList] = await Promise.all([
      getDocument(documentId.value),
      request<Member[]>("/members"),
    ]);
    detail.value = data;
    members.value = memberList;
    totalPages.value = data.document.page_count || 1;

    const queryPage = Number(route.query.page ?? 0);
    if (queryPage >= 1) page.value = Math.min(queryPage, totalPages.value);
    const queryBbox = String(route.query.bbox ?? "");
    if (queryBbox) {
      const values = queryBbox.split(",").map(Number);
      if (values.length === 4 && values.every((item) => Number.isFinite(item))) {
        deepBox.value = { id: "deep-link", bbox: values };
      }
    }
  } catch (err) {
    loadError.value = err instanceof ApiError ? err.message : "加载失败，请检查网络后重试";
  } finally {
    loading.value = false;
  }
}

function focusResult(item: LabResult) {
  activeResultId.value = item.id;
  if (item.page_no !== page.value) page.value = item.page_no;
}

function editResult(item: LabResult) {
  editing.value = item;
  editForm.value = {
    analyte_name: item.analyte_name,
    value_text: item.value_text,
    unit: item.unit ?? "",
    ref_low: item.ref_low === null ? "" : String(item.ref_low),
    ref_high: item.ref_high === null ? "" : String(item.ref_high),
  };
  editError.value = "";
}

async function saveResult() {
  if (!editing.value || !detail.value) return;
  saving.value = true;
  editError.value = "";
  try {
    const updated = await patchResult(documentId.value, editing.value.id, {
      analyte_name: editForm.value.analyte_name.trim(),
      value_text: editForm.value.value_text.trim(),
      unit: editForm.value.unit.trim() || null,
      ref_low: editForm.value.ref_low === "" ? null : Number(editForm.value.ref_low),
      ref_high: editForm.value.ref_high === "" ? null : Number(editForm.value.ref_high),
    });
    detail.value = {
      ...detail.value,
      results: detail.value.results.map((item) => (item.id === updated.id ? updated : item)),
    };
    editing.value = null;
  } catch (err) {
    editError.value = err instanceof ApiError ? err.message : "保存失败，检查网络后重试";
  } finally {
    saving.value = false;
  }
}

async function decide(item: LabResult, decision: "confirmed" | "rejected" | "pending") {
  rowBusyId.value = item.id;
  rowError.value = "";
  try {
    await patchResult(documentId.value, item.id, { review_status: decision });
    detail.value = await getDocument(documentId.value);
  } catch (err) {
    rowError.value = err instanceof ApiError ? err.message : "操作失败，请稍后重试";
  } finally {
    rowBusyId.value = "";
  }
}

async function confirmAll() {
  confirming.value = true;
  confirmError.value = "";
  try {
    detail.value = await confirmDocument(documentId.value);
  } catch (err) {
    confirmError.value = err instanceof ApiError ? err.message : "确认失败，请稍后重试";
  } finally {
    confirming.value = false;
  }
}

async function removeDocument() {
  deleting.value = true;
  deleteError.value = "";
  try {
    await deleteDocument(documentId.value);
    deleteOpen.value = false;
    router.push({ name: "documents" });
  } catch (err) {
    deleteError.value = err instanceof ApiError ? err.message : "删除失败，请稍后重试";
  } finally {
    deleting.value = false;
  }
}

function shiftPage(delta: number) {
  page.value = Math.min(Math.max(page.value + delta, 1), totalPages.value);
}

watch(
  () => props.id,
  () => {
    resetView();
    void load();
  },
  { immediate: true },
);
</script>

<template>
  <div class="detail-pane">
    <div class="detail-pane__head">
      <div class="detail-pane__titles">
        <h2 class="detail-pane__title">
          {{ doc ? titleOf(doc) : "报告原文" }}
          <span v-if="doc" class="badge" :class="statusOf(doc).tone">
            {{ statusOf(doc).label }}
          </span>
        </h2>
        <p class="detail-pane__meta">
          <template v-if="doc">
            {{ memberName }} · {{ doc.org ?? "未识别机构" }} ·
            {{ doc.doc_date ?? "未识别日期" }} · {{ sizeText(doc.file_size) }}
          </template>
          <SkeletonLine v-else-if="loading" width="260px" />
        </p>
      </div>
      <div v-if="doc" class="detail-pane__actions">
        <button
          v-if="canWrite && pendingCount > 0"
          class="btn btn--primary btn--sm"
          type="button"
          :disabled="confirming"
          @click="confirmAll"
        >
          {{ confirming ? "确认中…" : `确认 ${pendingCount} 项` }}
        </button>
        <button
          v-if="canWrite"
          class="btn btn--quiet-danger btn--sm"
          type="button"
          @click="deleteOpen = true"
        >
          删除
        </button>
      </div>
    </div>

    <div v-if="loadError" class="alert alert--error" role="alert">
      <span class="alert__icon" aria-hidden="true">!</span>
      <div class="alert__body">{{ loadError }}</div>
      <button class="btn btn--sm alert__action" type="button" @click="load">重试</button>
    </div>

    <div v-else-if="confirmError" class="alert alert--error alert--spaced" role="alert">
      <span class="alert__icon" aria-hidden="true">!</span>
      <div class="alert__body">{{ confirmError }}</div>
    </div>

    <div v-if="rowError" class="alert alert--error alert--spaced" role="alert">
      <span class="alert__icon" aria-hidden="true">!</span>
      <div class="alert__body">{{ rowError }}</div>
    </div>

    <div v-if="doc?.error_code === 'need_ocr'" class="alert alert--warn alert--spaced">
      <span class="alert__icon" aria-hidden="true">!</span>
      <div class="alert__body">
        这份 PDF 没有文本层（多半是扫描件或照片拼版），当前版本还不能自动识别其中的文字。
        可以先看原文；后续版本会补上 OCR。
      </div>
    </div>

    <div v-if="loading" class="detail-layout skeleton-root" aria-busy="true">
      <span class="visually-hidden">正在加载…</span>
      <div class="card viewer-card">
        <div class="viewer-toolbar">
          <SkeletonLine width="72px" />
          <div class="viewer-toolbar__nav">
            <span class="skeleton" style="width: 64px; height: 36px; border-radius: 8px"></span>
            <SkeletonLine width="72px" />
            <span class="skeleton" style="width: 64px; height: 36px; border-radius: 8px"></span>
          </div>
        </div>
        <div class="skeleton doc-skeleton-page"></div>
      </div>
      <aside class="card result-panel" aria-hidden="true">
        <div class="result-panel__head">
          <h2>指标</h2>
        </div>
        <SkeletonRows :rows="5" :row-height="64" :framed="false" actions />
      </aside>
    </div>

    <div v-else-if="doc" class="detail-layout">
      <div class="card viewer-card">
        <div class="viewer-toolbar">
          <span class="viewer-toolbar__label">{{ DOC_TYPE_LABEL[doc.doc_type] }}</span>
          <div class="viewer-toolbar__nav">
            <button class="btn btn--sm" type="button" :disabled="page <= 1" @click="shiftPage(-1)">
              上一页
            </button>
            <span class="viewer-toolbar__page">第 {{ page }} / {{ totalPages }} 页</span>
            <button
              class="btn btn--sm"
              type="button"
              :disabled="page >= totalPages"
              @click="shiftPage(1)"
            >
              下一页
            </button>
          </div>
        </div>
        <PageViewer
          :url="documentPageUrl(doc.id, page)"
          :width-pt="pageWidth"
          :height-pt="pageHeight"
          :boxes="pageBoxes"
          :active-id="activeResultId"
          @error="loadError = '原文这一页打不开，稍后重试或检查文件是否还在。'"
        />
      </div>

      <aside class="card result-panel" aria-label="抽取的指标">
        <div class="result-panel__head">
          <h2>指标</h2>
          <span class="result-panel__count">{{ results.length }} 项</span>
        </div>

        <p v-if="pendingCount > 0" class="result-panel__hint">
          黄色标记的数值来自自动识别，点开核对后再确认。
        </p>

        <p v-if="results.length === 0" class="result-panel__empty">
          这份资料没有识别出可结构化的检验指标，仍可在左侧查看原文，问答也会引用它。
        </p>

        <ul v-else class="result-list">
          <li
            v-for="item in results"
            :key="item.id"
            class="result-row"
            :class="{
              'is-active': item.id === activeResultId,
              'is-pending': item.review_status === 'pending',
            }"
          >
            <button class="result-row__main" type="button" @click="focusResult(item)">
              <span class="result-row__name">{{ item.analyte_name }}</span>
              <span class="result-row__value">
                {{ item.value_text }}
                <span v-if="item.unit" class="result-row__unit">{{ item.unit }}</span>
                <span v-if="item.flag === 'high' || item.flag === 'low'" class="result-row__flag">
                  {{ item.flag === "high" ? "↑ 偏高" : "↓ 偏低" }}
                </span>
              </span>
              <span class="result-row__ref">
                <template v-if="item.ref_low !== null || item.ref_high !== null">
                  参考
                  {{ item.ref_low ?? "?" }}–{{ item.ref_high ?? "?" }}
                  <template v-if="item.unit"> {{ item.unit }}</template>
                </template>
                <template v-else>报告未提供参考范围</template>
                · {{ FLAG_LABEL[item.flag] ?? "未判定" }}
              </span>
            </button>
            <div class="result-row__side">
              <span v-if="item.review_status === 'pending'" class="badge badge--warn">待确认</span>
              <span v-else-if="item.review_status === 'rejected'" class="badge badge--neutral">
                已忽略
              </span>
              <span v-else class="badge badge--neutral">已确认</span>
              <template v-if="canWrite">
                <button
                  v-if="item.review_status === 'pending'"
                  class="btn btn--primary btn--sm"
                  type="button"
                  :disabled="rowBusyId === item.id"
                  @click="decide(item, 'confirmed')"
                >
                  确认
                </button>
                <button
                  v-if="item.review_status === 'pending'"
                  class="btn btn--sm"
                  type="button"
                  :disabled="rowBusyId === item.id"
                  @click="decide(item, 'rejected')"
                >
                  忽略
                </button>
                <button
                  v-if="item.review_status !== 'pending'"
                  class="btn btn--sm"
                  type="button"
                  :disabled="rowBusyId === item.id"
                  @click="decide(item, 'pending')"
                >
                  恢复待确认
                </button>
                <button class="btn btn--sm" type="button" @click="editResult(item)">校正</button>
              </template>
            </div>
          </li>
        </ul>
      </aside>
    </div>

    <AppDialog
      :open="editing !== null"
      title="校正指标"
      description="保存后按数值与参考区间重新判定偏高或偏低。"
      :closable="!saving"
      @close="editing = null"
    >
      <div v-if="editError" class="alert alert--error" role="alert">
        <span class="alert__icon" aria-hidden="true">!</span>
        <div class="alert__body">{{ editError }}</div>
      </div>

      <div class="form-grid">
        <div class="field span-2">
          <label class="field__label" for="edit-name">指标名称</label>
          <input id="edit-name" v-model="editForm.analyte_name" class="input" />
        </div>
        <div class="field">
          <label class="field__label" for="edit-value">结果</label>
          <input id="edit-value" v-model="editForm.value_text" class="input" inputmode="decimal" />
        </div>
        <div class="field">
          <label class="field__label" for="edit-unit">单位</label>
          <input id="edit-unit" v-model="editForm.unit" class="input" />
        </div>
        <div class="field">
          <label class="field__label" for="edit-low">参考下限</label>
          <input id="edit-low" v-model="editForm.ref_low" class="input" inputmode="decimal" />
        </div>
        <div class="field">
          <label class="field__label" for="edit-high">参考上限</label>
          <input id="edit-high" v-model="editForm.ref_high" class="input" inputmode="decimal" />
        </div>
      </div>

      <template #footer>
        <button class="btn" type="button" :disabled="saving" @click="editing = null">取消</button>
        <button class="btn btn--primary" type="button" :disabled="saving" @click="saveResult">
          {{ saving ? "保存中…" : "保存校正" }}
        </button>
      </template>
    </AppDialog>

    <ConfirmActionDialog
      :open="deleteOpen"
      title="删除这份资料？"
      description="删除后进入回收站，7 天内可以恢复；到期会自动彻底删除，问答也不再引用它。"
      confirm-label="删除资料"
      :busy="deleting"
      :error="deleteError"
      confirm-text="删除"
      @close="deleteOpen = false"
      @confirm="removeDocument"
    />
  </div>
</template>
