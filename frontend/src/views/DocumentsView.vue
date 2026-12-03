<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { ApiError, request } from "@/api/client";
import { deleteDocument, listDocuments, uploadDocument } from "@/api/documents";
import type { DocumentSummary, Member } from "@/api/types";
import AppDialog from "@/components/AppDialog.vue";
import AppFilePicker from "@/components/controls/AppFilePicker.vue";
import AppSelect from "@/components/controls/AppSelect.vue";
import ConfirmActionDialog from "@/components/ConfirmActionDialog.vue";
import EmptyState from "@/components/EmptyState.vue";
import SkeletonLine from "@/components/skeletons/SkeletonLine.vue";
import SkeletonRows from "@/components/skeletons/SkeletonRows.vue";
import { useSessionStore } from "@/stores/session";
import { sizeText, statusOf, titleOf } from "@/utils/documents";

const session = useSessionStore();
const router = useRouter();
const route = useRoute();

const MAX_UPLOAD_BYTES = 25 * 1024 * 1024;
const UPLOAD_ACCEPT =
  ".pdf,.jpg,.jpeg,.png,.webp,.bmp,.tif,.tiff,.heic,.heif," +
  "application/pdf,image/jpeg,image/png,image/webp,image/bmp,image/tiff,image/heic,image/heif";

const members = ref<Member[]>([]);
const docs = ref<DocumentSummary[]>([]);
const loading = ref(true);
const loadError = ref("");
const filterMember = ref<string>("");

const uploadOpen = ref(false);
const uploadMember = ref<string>("");
const uploadFile = ref<File | null>(null);
const uploading = ref(false);
const uploadError = ref("");
const uploadNotice = ref("");

const deleteTarget = ref<DocumentSummary | null>(null);
const deleting = ref(false);
const deleteError = ref("");

const canWrite = computed(() => session.user?.role !== "viewer");
const memberName = computed(() => {
  const table = new Map(members.value.map((item) => [item.id, item.name]));
  return (id: string) => table.get(id) ?? "未知成员";
});
const filterLabel = computed(() =>
  filterMember.value ? memberName.value(filterMember.value) : "全部成员",
);
const memberOptions = computed(() =>
  members.value.map((item) => ({ value: item.id, label: `${item.name}（${item.relation}）` })),
);

async function loadMembers() {
  members.value = await request<Member[]>("/members");
}

async function loadDocs() {
  loading.value = true;
  loadError.value = "";
  try {
    docs.value = await listDocuments(filterMember.value || undefined);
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

function pickFilter(id: string) {
  filterMember.value = id;
  void loadDocs();
}

function openUpload() {
  uploadError.value = "";
  uploadNotice.value = "";
  uploadMember.value = filterMember.value || members.value[0]?.id || "";
  uploadFile.value = null;
  uploadOpen.value = true;
}

async function submitUpload() {
  if (!uploadFile.value) {
    uploadError.value = "请选择一份 PDF 报告";
    return;
  }
  uploading.value = true;
  uploadError.value = "";
  try {
    const result = await uploadDocument(uploadMember.value, uploadFile.value);
    uploadOpen.value = false;
    if (result.duplicate) {
      uploadNotice.value = "这份报告已经在库里，未重复导入";
      await loadDocs();
      return;
    }
    router.push({ name: "document-detail", params: { id: result.document_id } });
  } catch (err) {
    uploadError.value =
      err instanceof ApiError ? err.message : "上传失败，检查网络或文件大小后重试";
  } finally {
    uploading.value = false;
  }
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
    docs.value = docs.value.filter((item) => item.id !== deleteTarget.value?.id);
    deleteTarget.value = null;
  } catch (err) {
    deleteError.value = err instanceof ApiError ? err.message : "删除失败，请稍后重试";
  } finally {
    deleting.value = false;
  }
}

onMounted(boot);
</script>

<template>
  <section class="page-shell">
    <div class="page-head">
      <div>
        <h1>文档库</h1>
        <p class="page-head__desc">
          导入报告后自动拆出指标，待确认的数值建议先核对原文再使用。
        </p>
      </div>
      <div class="page-head__actions">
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

    <div class="docs-layout">
      <aside class="docs-filter" aria-label="按成员筛选">
        <p class="docs-filter__label">成员</p>
        <template v-if="loading">
          <span v-for="i in 4" :key="i" class="skeleton docs-filter__skeleton" aria-hidden="true"></span>
        </template>
        <template v-else>
          <button
            class="docs-filter__item"
            :class="{ 'is-active': filterMember === '' }"
            type="button"
            @click="pickFilter('')"
          >
            全部成员
          </button>
          <button
            v-for="item in members"
            :key="item.id"
            class="docs-filter__item"
            :class="{ 'is-active': item.id === filterMember }"
            type="button"
            @click="pickFilter(item.id)"
          >
            {{ item.name }}
          </button>
        </template>
      </aside>

      <div class="docs-main">
        <p v-if="!loading" class="docs-count">{{ filterLabel }} · {{ docs.length }} 份资料</p>
        <p v-else class="docs-count"><SkeletonLine width="128px" /></p>

        <div v-if="loading" class="skeleton-root" aria-busy="true">
          <span class="visually-hidden">正在加载…</span>
          <SkeletonRows :rows="4" :row-height="64" actions />
        </div>

        <EmptyState
          v-else-if="docs.length === 0"
          title="还没有导入资料"
          :description="
            canWrite
              ? '把体检报告、门诊记录或处方 PDF 放进来，系统会拆出指标并保留原文位置。'
              : '这位成员暂时没有资料，等家庭管理员导入后再来看。'
          "
        >
          <button
            v-if="canWrite"
            class="btn btn--primary"
            type="button"
            :disabled="members.length === 0"
            @click="openUpload"
          >
            导入第一份报告
          </button>
        </EmptyState>

        <ul v-else class="doc-list">
          <li v-for="doc in docs" :key="doc.id" class="doc-row">
            <RouterLink
              class="doc-row__main"
              :to="{ name: 'document-detail', params: { id: doc.id } }"
            >
              <span class="doc-row__title">{{ titleOf(doc) }}</span>
              <span class="doc-row__meta">
                {{ doc.org ?? "未识别机构" }} · {{ memberName(doc.member_id) }} ·
                {{ sizeText(doc.file_size) }}
                <template v-if="doc.page_count"> · {{ doc.page_count }} 页</template>
              </span>
            </RouterLink>
            <div class="doc-row__side">
              <span class="badge" :class="statusOf(doc).tone">{{ statusOf(doc).label }}</span>
              <button
                v-if="canWrite"
                class="btn btn--quiet-danger"
                type="button"
                @click="askDelete(doc)"
              >
                删除
              </button>
            </div>
          </li>
        </ul>
      </div>
    </div>

    <AppDialog
      :open="uploadOpen"
      title="导入报告"
      description="支持 PDF 与常见图片格式，单份不超过 25MB。同一份文件重复上传不会建两条记录。"
      @close="uploadOpen = false"
    >
      <div v-if="uploadError" class="alert alert--error" role="alert">
        <span class="alert__icon" aria-hidden="true">!</span>
        <div class="alert__body">{{ uploadError }}</div>
      </div>

      <div class="field">
        <label class="field__label" for="upload-member">这份报告属于谁</label>
        <AppSelect id="upload-member" v-model="uploadMember" :options="memberOptions" />
      </div>

      <div class="field">
        <label class="field__label" for="upload-file">选择文件</label>
        <AppFilePicker
          id="upload-file"
          v-model="uploadFile"
          :accept="UPLOAD_ACCEPT"
          :max-size="MAX_UPLOAD_BYTES"
          :disabled="uploading"
          type-error="只支持 PDF 或 JPG、PNG、WebP、BMP、TIFF、HEIC 图片，请重新选择"
        />
        <p class="field__hint">
          支持 PDF、JPG、PNG、WebP、BMP、TIFF、HEIC；单份不超过 25MB；扫描件或拍照图片均可导入。
        </p>
        <p class="field__hint">文件只保存在这台电脑上，不会上传到外部服务。</p>
      </div>

      <template #footer>
        <button class="btn" type="button" :disabled="uploading" @click="uploadOpen = false">
          取消
        </button>
        <button class="btn btn--primary" type="button" :disabled="uploading" @click="submitUpload">
          {{ uploading ? "解析中…" : "导入并解析" }}
        </button>
      </template>
    </AppDialog>

    <ConfirmActionDialog
      :open="deleteTarget !== null"
      title="删除这份资料？"
      :description="`删除后，该报告的原文、切片与已抽取指标都会移除，问答也不再引用它。此操作无法撤销。`"
      confirm-label="删除资料"
      :busy="deleting"
      :error="deleteError"
      confirm-text="删除"
      @close="deleteTarget = null"
      @confirm="confirmDelete"
    />
  </section>
</template>
