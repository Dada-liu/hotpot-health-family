<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { ApiError, request } from "@/api/client";
import { waitForJob } from "@/api/jobs";
import {
  deleteDocument,
  listDocuments,
  listTrash,
  purgeDocument,
  restoreDocument,
  uploadDocument,
} from "@/api/documents";
import type { DocumentQuery, DocumentSummary, Member } from "@/api/types";
import AppDialog from "@/components/AppDialog.vue";
import AppMultiFilePicker from "@/components/controls/AppMultiFilePicker.vue";
import AppSelect from "@/components/controls/AppSelect.vue";
import ConfirmActionDialog from "@/components/ConfirmActionDialog.vue";
import EmptyState from "@/components/EmptyState.vue";
import SkeletonLine from "@/components/skeletons/SkeletonLine.vue";
import SkeletonRows from "@/components/skeletons/SkeletonRows.vue";
import { useSessionStore } from "@/stores/session";
import { DOC_TYPE_LABEL, sizeText, statusOf, titleOf } from "@/utils/documents";

const session = useSessionStore();
const router = useRouter();
const route = useRoute();

const MAX_UPLOAD_BYTES = 25 * 1024 * 1024;
const MAX_BATCH_FILES = 20;
const UPLOAD_ACCEPT =
  ".pdf,.jpg,.jpeg,.png,.webp,.bmp,.tif,.tiff,.heic,.heif," +
  "application/pdf,image/jpeg,image/png,image/webp,image/bmp,image/tiff,image/heic,image/heif";

const members = ref<Member[]>([]);
const docs = ref<DocumentSummary[]>([]);
const total = ref(0);
const page = ref(1);
const pageSize = 20;
const loading = ref(true);
const loadError = ref("");

const filterMember = ref("");
const filterType = ref("");
const filterFrom = ref("");
const filterTo = ref("");
const searchInput = ref("");
const filterQ = ref("");

const uploadOpen = ref(false);
const uploadMember = ref("");
const uploadFiles = ref<File[]>([]);
const uploading = ref(false);
const uploadError = ref("");
const uploadNotice = ref("");
const uploadProgress = ref({ done: 0, total: 0, current: "" });
const uploadResults = ref<{ name: string; message: string; tone: "ok" | "warn" | "error" }[]>([]);

const deleteTarget = ref<DocumentSummary | null>(null);
const deleting = ref(false);
const deleteError = ref("");

const trashOpen = ref(false);
const trash = ref<DocumentSummary[]>([]);
const trashLoading = ref(false);
const trashError = ref("");
const trashBusyId = ref("");
const purgeTarget = ref<DocumentSummary | null>(null);

const canWrite = computed(() => session.user?.role !== "viewer");
const activeId = computed(() => String(route.params.id ?? ""));
const memberName = computed(() => {
  const table = new Map(members.value.map((item) => [item.id, item.name]));
  return (id: string) => table.get(id) ?? "未知成员";
});
const filterLabel = computed(() =>
  filterMember.value ? memberName.value(filterMember.value) : "全部成员",
);
const memberOptions = computed(() => [
  { value: "", label: "全部成员" },
  ...members.value.map((item) => ({ value: item.id, label: `${item.name}（${item.relation}）` })),
]);
const uploadMemberOptions = computed(() =>
  members.value.map((item) => ({ value: item.id, label: `${item.name}（${item.relation}）` })),
);
const typeOptions = computed(() => [
  { value: "", label: "全部类型" },
  ...Object.entries(DOC_TYPE_LABEL).map(([value, label]) => ({ value, label })),
]);
const hasFilters = computed(
  () =>
    Boolean(filterMember.value || filterType.value || filterFrom.value || filterTo.value || filterQ.value),
);
const totalPages = computed(() => Math.max(Math.ceil(total.value / pageSize), 1));

async function loadMembers() {
  members.value = await request<Member[]>("/members");
}

function currentQuery(): DocumentQuery {
  return {
    memberId: filterMember.value || undefined,
    docType: filterType.value || undefined,
    from: filterFrom.value || undefined,
    to: filterTo.value || undefined,
    q: filterQ.value || undefined,
    page: page.value,
    size: pageSize,
  };
}

async function loadDocs() {
  loading.value = true;
  loadError.value = "";
  try {
    const result = await listDocuments(currentQuery());
    docs.value = result.items;
    total.value = result.total;
    if (page.value > 1 && result.items.length === 0 && result.total > 0) {
      page.value = Math.max(Math.ceil(result.total / pageSize), 1);
      await loadDocs();
    }
  } catch (err) {
    loadError.value = err instanceof ApiError ? err.message : "加载失败，请检查网络后重试";
  } finally {
    loading.value = false;
  }
}

async function boot() {
  try {
    await loadMembers();
    const queryMember = String(route.query.member ?? "");
    if (queryMember && members.value.some((item) => item.id === queryMember)) {
      filterMember.value = queryMember;
    }
    await loadDocs();
  } catch (err) {
    loadError.value = err instanceof ApiError ? err.message : "加载失败，请检查网络后重试";
    loading.value = false;
  }
}

function applyFilters() {
  filterQ.value = searchInput.value.trim();
  page.value = 1;
  void loadDocs();
}

function changeFilter() {
  page.value = 1;
  void loadDocs();
}

function clearFilters() {
  filterMember.value = "";
  filterType.value = "";
  filterFrom.value = "";
  filterTo.value = "";
  searchInput.value = "";
  filterQ.value = "";
  page.value = 1;
  void loadDocs();
}

function gotoPage(next: number) {
  const target = Math.min(Math.max(next, 1), totalPages.value);
  if (target === page.value) return;
  page.value = target;
  void loadDocs();
}

function openUpload() {
  uploadError.value = "";
  uploadNotice.value = "";
  uploadMember.value = filterMember.value || members.value[0]?.id || "";
  uploadFiles.value = [];
  uploadResults.value = [];
  uploadProgress.value = { done: 0, total: 0, current: "" };
  uploadOpen.value = true;
}

async function submitUpload() {
  if (uploadFiles.value.length === 0) {
    uploadError.value = "请先选择要导入的文件";
    return;
  }
  uploading.value = true;
  uploadError.value = "";
  uploadResults.value = [];
  const files = [...uploadFiles.value];
  uploadProgress.value = { done: 0, total: files.length, current: files[0]?.name ?? "" };
  let duplicate = 0;
  let failed = 0;
  let lastId = "";
  for (const [index, file] of files.entries()) {
    uploadProgress.value = { done: index, total: files.length, current: file.name };
    try {
      const result = await uploadDocument(uploadMember.value, file);
      lastId = result.document_id;
      if (result.duplicate) {
        duplicate += 1;
        uploadResults.value.push({ name: file.name, message: "已在库中，跳过", tone: "warn" });
      } else {
        if (result.job_id && result.status !== "indexed") {
          const job = await waitForJob(result.job_id);
          if (job.status !== "succeeded") {
            throw new ApiError("job_failed", `解析失败：${job.error_code ?? "未知错误"}`, 500);
          }
        }
        uploadResults.value.push({ name: file.name, message: "导入成功", tone: "ok" });
      }
    } catch (err) {
      failed += 1;
      uploadResults.value.push({
        name: file.name,
        message: err instanceof ApiError ? err.message : "导入失败",
        tone: "error",
      });
    }
    uploadProgress.value = { done: index + 1, total: files.length, current: file.name };
  }
  uploading.value = false;
  await loadDocs();

  if (files.length === 1 && failed === 0 && !duplicate) {
    uploadOpen.value = false;
    router.push({ name: "document-detail", params: { id: lastId } });
    return;
  }
  const ok = files.length - duplicate - failed;
  uploadNotice.value = `本次导入 ${ok} 份${duplicate ? `，${duplicate} 份重复已跳过` : ""}${
    failed ? `，${failed} 份失败` : ""
  }。`;
  uploadFiles.value = [];
}

function askDelete(doc: DocumentSummary) {
  deleteError.value = "";
  deleteTarget.value = doc;
}

async function confirmDelete() {
  if (!deleteTarget.value) return;
  deleting.value = true;
  deleteError.value = "";
  try {
    await deleteDocument(deleteTarget.value.id);
    if (activeId.value === deleteTarget.value.id) {
      router.push({ name: "documents" });
    }
    deleteTarget.value = null;
    await loadDocs();
  } catch (err) {
    deleteError.value = err instanceof ApiError ? err.message : "删除失败，请稍后重试";
  } finally {
    deleting.value = false;
  }
}

async function openTrash() {
  trashOpen.value = true;
  trashLoading.value = true;
  trashError.value = "";
  try {
    trash.value = await listTrash();
  } catch (err) {
    trashError.value = err instanceof ApiError ? err.message : "回收站加载失败";
  } finally {
    trashLoading.value = false;
  }
}

async function restore(item: DocumentSummary) {
  trashBusyId.value = item.id;
  trashError.value = "";
  try {
    await restoreDocument(item.id);
    trash.value = trash.value.filter((doc) => doc.id !== item.id);
    await loadDocs();
  } catch (err) {
    trashError.value = err instanceof ApiError ? err.message : "恢复失败";
  } finally {
    trashBusyId.value = "";
  }
}

async function purge() {
  const item = purgeTarget.value;
  if (!item) return;
  trashBusyId.value = item.id;
  trashError.value = "";
  try {
    await purgeDocument(item.id);
    trash.value = trash.value.filter((doc) => doc.id !== item.id);
    purgeTarget.value = null;
  } catch (err) {
    trashError.value = err instanceof ApiError ? err.message : "彻底删除失败";
  } finally {
    trashBusyId.value = "";
  }
}

// 详情里删除后会回到 /documents，左侧列表要跟着刷新
watch(
  () => route.params.id,
  (id) => {
    if (!id) void loadDocs();
  },
);

onMounted(boot);
</script>

<template>
  <section class="page-shell">
    <div class="page-head">
      <div>
        <h1>文档库</h1>
        <p class="page-head__desc">
          左侧选一份报告，右侧看原文与抽出的指标；待确认的数值建议先核对原文再使用。
        </p>
      </div>
      <div class="page-head__actions">
        <button v-if="canWrite" class="btn" type="button" @click="openTrash">回收站</button>
        <button
          v-if="canWrite"
          class="btn btn--primary"
          type="button"
          :disabled="members.length === 0"
          @click="openUpload"
        >
          导入报告
        </button>
      </div>
    </div>

    <div v-if="loadError" class="alert alert--error" role="alert">
      <span class="alert__icon" aria-hidden="true">!</span>
      <div class="alert__body">{{ loadError }}</div>
      <button class="btn btn--sm alert__action" type="button" @click="boot">重试</button>
    </div>

    <div v-if="uploadNotice" class="alert alert--spaced" role="status">
      <span class="alert__icon" aria-hidden="true">i</span>
      <div class="alert__body">{{ uploadNotice }}</div>
      <button class="btn btn--sm alert__action" type="button" @click="uploadNotice = ''">
        知道了
      </button>
    </div>

    <form class="docs-toolbar" role="search" @submit.prevent="applyFilters">
      <AppSelect
        v-model="filterMember"
        class="docs-toolbar__member"
        :options="memberOptions"
        aria-label="按成员筛选"
        @update:model-value="changeFilter"
      />
      <input
        v-model="searchInput"
        class="input docs-toolbar__search"
        type="search"
        placeholder="搜机构或报告里的关键词"
        aria-label="搜索文档"
      />
      <AppSelect
        v-model="filterType"
        :options="typeOptions"
        aria-label="按类型筛选"
        @update:model-value="changeFilter"
      />
      <label class="docs-toolbar__date">
        <span class="tiny">从</span>
        <input
          v-model="filterFrom"
          class="input"
          type="date"
          aria-label="起始日期"
          @change="changeFilter"
        />
      </label>
      <label class="docs-toolbar__date">
        <span class="tiny">到</span>
        <input
          v-model="filterTo"
          class="input"
          type="date"
          aria-label="结束日期"
          @change="changeFilter"
        />
      </label>
      <button class="btn btn--sm" type="submit">筛选</button>
      <button v-if="hasFilters" class="btn btn--ghost btn--sm" type="button" @click="clearFilters">
        清除
      </button>
    </form>

    <div class="docs-split">
      <aside class="docs-list" aria-label="报告列表">
        <p v-if="!loading" class="docs-count">
          {{ filterLabel }} · 共 {{ total }} 份
          <template v-if="totalPages > 1"> · {{ page }} / {{ totalPages }} 页</template>
        </p>
        <p v-else class="docs-count"><SkeletonLine width="128px" /></p>

        <div v-if="loading" class="skeleton-root" aria-busy="true">
          <span class="visually-hidden">正在加载…</span>
          <SkeletonRows :rows="4" :row-height="64" actions />
        </div>

        <EmptyState
          v-else-if="docs.length === 0"
          :title="hasFilters ? '没有符合条件的资料' : '还没有导入资料'"
          :description="
            hasFilters
              ? '换个关键词或放宽日期范围再试。'
              : canWrite
                ? '把体检报告、门诊记录或处方 PDF 放进来，系统会拆出指标并保留原文位置。'
                : '这位成员暂时没有资料，等家庭管理员导入后再来看。'
          "
        >
          <button v-if="hasFilters" class="btn" type="button" @click="clearFilters">清除筛选</button>
          <button
            v-else-if="canWrite"
            class="btn btn--primary"
            type="button"
            :disabled="members.length === 0"
            @click="openUpload"
          >
            导入第一份报告
          </button>
        </EmptyState>

        <template v-else>
          <ul class="doc-list">
            <li
              v-for="doc in docs"
              :key="doc.id"
              class="doc-row"
              :class="{ 'is-active': doc.id === activeId }"
            >
              <RouterLink
                class="doc-row__main"
                :to="{ name: 'document-detail', params: { id: doc.id } }"
              >
                <span class="doc-row__title">{{ titleOf(doc) }}</span>
                <span class="doc-row__meta">
                  {{ doc.org ?? "未识别机构" }} · {{ memberName(doc.member_id) }}
                  <template v-if="doc.page_count"> · {{ doc.page_count }} 页</template>
                </span>
                <span class="doc-row__meta">
                  <span class="badge" :class="statusOf(doc).tone">{{ statusOf(doc).label }}</span>
                  · {{ sizeText(doc.file_size) }}
                </span>
              </RouterLink>
              <div class="doc-row__side">
                <button
                  v-if="canWrite"
                  class="btn btn--quiet-danger btn--sm"
                  type="button"
                  @click="askDelete(doc)"
                >
                  删除
                </button>
              </div>
            </li>
          </ul>

          <nav v-if="totalPages > 1" class="docs-pager" aria-label="分页">
            <button class="btn btn--sm" type="button" :disabled="page <= 1" @click="gotoPage(page - 1)">
              上一页
            </button>
            <span class="tiny">{{ page }} / {{ totalPages }}</span>
            <button
              class="btn btn--sm"
              type="button"
              :disabled="page >= totalPages"
              @click="gotoPage(page + 1)"
            >
              下一页
            </button>
          </nav>
        </template>
      </aside>

      <section class="docs-detail" aria-label="报告详情">
        <RouterView v-if="activeId" />
        <EmptyState
          v-else
          title="从左边选一份报告"
          description="选中后这里显示原文页、抽出的指标与待确认项。"
        >
          <button
            v-if="canWrite"
            class="btn btn--primary"
            type="button"
            :disabled="members.length === 0"
            @click="openUpload"
          >
            导入报告
          </button>
        </EmptyState>
      </section>
    </div>

    <AppDialog
      :open="uploadOpen"
      title="导入报告"
      :description="`支持 PDF 与常见图片格式，一次最多 ${MAX_BATCH_FILES} 份，单份不超过 25MB。同一份文件重复上传不会建两条记录。`"
      :closable="!uploading"
      @close="uploadOpen = false"
    >
      <div v-if="uploadError" class="alert alert--error" role="alert">
        <span class="alert__icon" aria-hidden="true">!</span>
        <div class="alert__body">{{ uploadError }}</div>
      </div>

      <div class="field">
        <label class="field__label" for="upload-member">这些报告属于谁</label>
        <AppSelect id="upload-member" v-model="uploadMember" :options="uploadMemberOptions" />
      </div>

      <div class="field">
        <label class="field__label" for="upload-file">选择文件</label>
        <AppMultiFilePicker
          id="upload-file"
          v-model="uploadFiles"
          :accept="UPLOAD_ACCEPT"
          :max-size="MAX_UPLOAD_BYTES"
          :max-files="MAX_BATCH_FILES"
          :disabled="uploading"
          type-error="只支持 PDF 或 JPG、PNG、WebP、BMP、TIFF、HEIC 图片，请重新选择"
        />
        <p class="field__hint">文件只保存在这台电脑上，不会上传到外部服务。</p>
      </div>

      <div v-if="uploading || uploadResults.length > 0" class="upload-progress" aria-live="polite">
        <p v-if="uploading" class="tiny">
          正在处理 {{ uploadProgress.done }} / {{ uploadProgress.total }}：
          {{ uploadProgress.current }}
        </p>
        <ul v-if="uploadResults.length > 0" class="upload-progress__list">
          <li v-for="item in uploadResults" :key="item.name" :class="`is-${item.tone}`">
            <span class="upload-progress__name">{{ item.name }}</span>
            <span>{{ item.message }}</span>
          </li>
        </ul>
      </div>

      <template #footer>
        <button class="btn" type="button" :disabled="uploading" @click="uploadOpen = false">
          取消
        </button>
        <button
          class="btn btn--primary"
          type="button"
          :disabled="uploading || uploadFiles.length === 0"
          @click="submitUpload"
        >
          {{ uploading ? `处理中 ${uploadProgress.done}/${uploadProgress.total}` : "导入并解析" }}
        </button>
      </template>
    </AppDialog>

    <ConfirmActionDialog
      :open="deleteTarget !== null"
      title="删除这份资料？"
      description="删除后进入回收站，7 天内可以恢复；到期会自动彻底删除，问答也不再引用它。"
      confirm-label="删除资料"
      :busy="deleting"
      :error="deleteError"
      confirm-text="删除"
      @close="deleteTarget = null"
      @confirm="confirmDelete"
    />

    <AppDialog
      :open="trashOpen"
      title="回收站"
      description="删除的资料保留 7 天；恢复后重新参与检索，彻底删除不可撤销。"
      @close="trashOpen = false"
    >
      <div v-if="trashError" class="alert alert--error" role="alert">
        <span class="alert__icon" aria-hidden="true">!</span>
        <div class="alert__body">{{ trashError }}</div>
      </div>
      <p v-if="trashLoading" class="tiny">正在加载…</p>
      <p v-else-if="trash.length === 0" class="result-panel__empty">回收站是空的。</p>
      <ul v-else class="trash-list">
        <li v-for="item in trash" :key="item.id" class="trash-list__row">
          <div class="trash-list__main">
            <span class="trash-list__title">{{ titleOf(item) }}</span>
            <span class="tiny">{{ memberName(item.member_id) }} · {{ sizeText(item.file_size) }}</span>
          </div>
          <div class="trash-list__actions">
            <button
              class="btn btn--sm"
              type="button"
              :disabled="trashBusyId === item.id"
              @click="restore(item)"
            >
              恢复
            </button>
            <button
              class="btn btn--quiet-danger btn--sm"
              type="button"
              :disabled="trashBusyId === item.id"
              @click="purgeTarget = item"
            >
              彻底删除
            </button>
          </div>
        </li>
      </ul>
    </AppDialog>

    <ConfirmActionDialog
      :open="purgeTarget !== null"
      title="彻底删除这份资料？"
      description="原文、切片与已抽取指标都会移除，回收站也无法再恢复。"
      confirm-label="彻底删除"
      :busy="trashBusyId !== ''"
      :error="trashError"
      confirm-text="删除"
      @close="purgeTarget = null"
      @confirm="purge"
    />
  </section>
</template>

<style scoped>
.docs-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
}

.docs-toolbar__member {
  min-width: 168px;
}

.docs-toolbar__search {
  flex: 1 1 220px;
  min-width: 180px;
}

.docs-toolbar__date {
  display: flex;
  align-items: center;
  gap: 4px;
}

.docs-toolbar__date .input {
  width: 140px;
}

.docs-split {
  display: grid;
  grid-template-columns: 320px minmax(0, 1fr);
  gap: 16px;
  align-items: start;
}

.docs-list,
.docs-detail {
  min-width: 0;
}

.docs-pager {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  padding: 14px 0 4px;
}

.upload-progress {
  display: grid;
  gap: 6px;
  margin-top: 10px;
}

.upload-progress__list {
  display: grid;
  gap: 4px;
  margin: 0;
  padding: 0;
  list-style: none;
  font-size: 13px;
}

.upload-progress__list li {
  display: flex;
  gap: 8px;
  justify-content: space-between;
}

.upload-progress__list .is-ok {
  color: var(--ok, #16794a);
}

.upload-progress__list .is-warn {
  color: var(--ink-3);
}

.upload-progress__list .is-error {
  color: var(--danger);
}

.upload-progress__name {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.trash-list {
  display: grid;
  gap: 8px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.trash-list__row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
}

.trash-list__main {
  display: grid;
  flex: 1 1 auto;
  gap: 2px;
  min-width: 0;
}

.trash-list__title {
  overflow: hidden;
  font-size: 14px;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.trash-list__actions {
  display: flex;
  flex: 0 0 auto;
  gap: 6px;
}

@media (max-width: 1180px) {
  .docs-split {
    grid-template-columns: minmax(240px, 280px) minmax(0, 1fr);
  }
}

@media (max-width: 900px) {
  .docs-split {
    grid-template-columns: minmax(0, 1fr);
    gap: 12px;
  }

  .docs-list {
    max-height: 46vh;
    overflow-y: auto;
  }
}
</style>
