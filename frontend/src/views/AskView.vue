<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { ApiError, request } from "@/api/client";
import { askQuestion, askQuestionStream } from "@/api/qa";
import type { AskAnswer, Citation, Member } from "@/api/types";
import EmptyState from "@/components/EmptyState.vue";
import SkeletonLine from "@/components/skeletons/SkeletonLine.vue";
import TrendChart from "@/components/TrendChart.vue";

const router = useRouter();

const members = ref<Member[]>([]);
const memberId = ref("");
const scope = ref<"self" | "all">("self");
const loadingMembers = ref(true);
const loadError = ref("");

const question = ref("");
const asking = ref(false);
const askError = ref("");
const answer = ref<AskAnswer | null>(null);
const partial = ref<AskAnswer | null>(null);
const activeHandle = ref<string | null>(null);
const conversationId = ref<string | null>(null);

const SUGGESTIONS = ["最近一次总胆固醇是多少？", "血糖有没有偏高？", "医生对饮食有什么建议？"];

const currentMember = computed(() => members.value.find((item) => item.id === memberId.value));
const scopeLabel = computed(() =>
  scope.value === "all" ? "全家" : currentMember.value ? `「${currentMember.value.name}」` : "",
);

type Segment = { type: "text"; value: string } | { type: "cite"; handle: string; index: number };

const segments = computed<Segment[]>(() => {
  const text = answer.value?.answer ?? "";
  const list: Segment[] = [];
  let cursor = 0;
  for (const match of text.matchAll(/\[S(\d+)\]/g)) {
    const start = match.index ?? 0;
    if (start > cursor) list.push({ type: "text", value: text.slice(cursor, start) });
    list.push({ type: "cite", handle: `S${match[1]}`, index: Number(match[1]) });
    cursor = start + match[0].length;
  }
  if (cursor < text.length) list.push({ type: "text", value: text.slice(cursor) });
  return list;
});

const citations = computed(() => answer.value?.citations ?? partial.value?.citations ?? []);
const isRefusal = computed(() => Boolean(answer.value?.risk && answer.value.risk !== "none"));
const isEmergency = computed(() => answer.value?.risk === "emergency");
const isNoAnswer = computed(() => answer.value?.intent === "no_answer");

async function loadMembers() {
  loadingMembers.value = true;
  loadError.value = "";
  try {
    members.value = await request<Member[]>("/members");
    if (!memberId.value && members.value.length > 0) {
      memberId.value = members.value[0].id;
    }
  } catch (err) {
    loadError.value = err instanceof ApiError ? err.message : "成员加载失败，请稍后重试";
  } finally {
    loadingMembers.value = false;
  }
}

function switchMember(id: string) {
  if (id === memberId.value && scope.value === "self") return;
  scope.value = "self";
  memberId.value = id;
  resetThread();
}

function switchAll() {
  if (scope.value === "all") return;
  scope.value = "all";
  resetThread();
}

function resetThread() {
  answer.value = null;
  partial.value = null;
  askError.value = "";
  activeHandle.value = null;
  conversationId.value = null;
}

function ensurePartial(): AskAnswer {
  if (!partial.value) {
    partial.value = {
      intent: "",
      answer: "",
      citations: [],
      risk: null,
      note: null,
      degraded: false,
      latency_ms: 0,
      conversation_id: null,
      context_note: null,
      member_scope: scope.value,
      series: [],
    };
  }
  return partial.value as AskAnswer;
}

function asCitation(raw: Record<string, unknown>): Citation {
  return {
    handle: String(raw.h ?? ""),
    kind: (raw.kind as Citation["kind"]) ?? "chunk",
    document_id: String(raw.document_id ?? ""),
    page_no: (raw.page_no as number | null) ?? null,
    bbox: (raw.bbox as number[] | null) ?? null,
    title: String(raw.title ?? "档案文档"),
    snippet: String(raw.snippet ?? ""),
    unconfirmed: Boolean(raw.unconfirmed),
    member_name: (raw.member_name as string | null) ?? null,
  };
}

function startOver() {
  conversationId.value = null;
  answer.value = null;
  askError.value = "";
  activeHandle.value = null;
  question.value = "";
}

async function submit() {
  const text = question.value.trim();
  if (!text) return;
  if (scope.value === "self" && !memberId.value) return;
  asking.value = true;
  askError.value = "";
  activeHandle.value = null;
  answer.value = null;
  partial.value = null;
  let streamError = "";
  const options = {
    memberId: scope.value === "all" ? null : memberId.value,
    scope: scope.value,
    conversationId: conversationId.value,
  };
  try {
    await askQuestionStream(text, options, (event, raw) => {
      const data = raw as Record<string, unknown>;
      if (event === "route") {
        ensurePartial().intent = String(data.intent ?? "");
      } else if (event === "evidence") {
        const handles = (data.handles as Record<string, unknown>[] | undefined) ?? [];
        ensurePartial().citations = handles.map(asCitation);
      } else if (event === "token") {
        ensurePartial().answer += String(data.text ?? "");
      } else if (event === "reset") {
        ensurePartial().answer = String(data.text ?? "");
      } else if (event === "warning") {
        ensurePartial().note = String(data.message ?? "");
      } else if (event === "error") {
        streamError = String(data.message ?? "回答生成失败");
      } else if (event === "done" && data.result) {
        answer.value = data.result as AskAnswer;
        conversationId.value = answer.value.conversation_id;
        partial.value = null;
      }
    });
    if (streamError) throw new ApiError("stream_failed", streamError, 500);
    if (!answer.value && !partial.value) {
      answer.value = await askQuestion(text, options);
      conversationId.value = answer.value.conversation_id;
      partial.value = null;
    }
  } catch (err) {
    answer.value = null;
    partial.value = null;
    askError.value =
      err instanceof ApiError ? err.message : "提问失败，检查网络后再试一次";
  } finally {
    asking.value = false;
  }
}

function useSuggestion(text: string) {
  question.value = text;
  void submit();
}

function pickCitation(item: Citation) {
  activeHandle.value = item.handle;
  document
    .querySelector(`[data-citation="${item.handle}"]`)
    ?.scrollIntoView({ block: "nearest", behavior: "smooth" });
}

function pickByHandle(handle: string) {
  const item = citations.value.find((entry) => entry.handle === handle);
  if (item) pickCitation(item);
}

function openSource(item: Citation) {
  const query: Record<string, string> = {};
  if (item.page_no) query.page = String(item.page_no);
  if (item.bbox) query.bbox = item.bbox.join(",");
  router.push({ name: "document-detail", params: { id: item.document_id }, query });
}

function openPoint(documentId: string, pageNo?: number | null) {
  const query: Record<string, string> = {};
  if (pageNo) query.page = String(pageNo);
  router.push({ name: "document-detail", params: { id: documentId }, query });
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    void submit();
  }
}

onMounted(loadMembers);
</script>

<template>
  <section class="page-shell">
    <div class="page-head">
      <div>
        <h1>问答</h1>
        <p class="page-head__desc">
          回答只基于已导入的报告，每句都标出来源；拿不准时会直说没有依据。
        </p>
      </div>
    </div>

    <div v-if="loadError" class="alert alert--error" role="alert">
      <span class="alert__icon" aria-hidden="true">!</span>
      <div class="alert__body">{{ loadError }}</div>
      <button class="btn btn--sm alert__action" type="button" @click="loadMembers">重试</button>
    </div>

    <div class="member-switch" role="group" aria-label="选择提问对象">
      <template v-if="loadingMembers">
        <span
          v-for="width in [72, 88, 64]"
          :key="width"
          class="skeleton"
          :style="{ width: `${width}px`, height: '40px', borderRadius: '999px' }"
          aria-hidden="true"
        ></span>
      </template>
      <template v-else>
        <button
          v-for="item in members"
          :key="item.id"
          class="member-chip"
          :class="{ 'is-active': scope === 'self' && item.id === memberId }"
          type="button"
          @click="switchMember(item.id)"
        >
          {{ item.name }}
        </button>
        <button
          v-if="members.length > 1"
          class="member-chip"
          :class="{ 'is-active': scope === 'all' }"
          type="button"
          @click="switchAll"
        >
          全家
        </button>
      </template>
    </div>

    <div class="ask-layout">
      <div class="ask-main">
        <form class="card ask-form" @submit.prevent="submit">
          <div v-if="conversationId" class="ask-thread">
            <span class="tiny">这条会接着上一轮理解，比如「它的参考范围呢」</span>
            <button class="btn btn--ghost btn--sm" type="button" @click="startOver">
              新对话
            </button>
          </div>
          <label class="field__label" for="ask-input">
            想问{{ scopeLabel }}什么
          </label>
          <textarea
            id="ask-input"
            v-model="question"
            class="input ask-input"
            rows="3"
            maxlength="500"
            placeholder="例如：最近一次肌酐是多少？报告里对饮食有什么建议？"
            :disabled="asking || members.length === 0"
            @keydown="onKeydown"
          ></textarea>
          <div class="ask-form__foot">
            <span class="ask-form__hint">Enter 发送，Shift + Enter 换行</span>
            <button
              class="btn btn--primary"
              type="submit"
              :disabled="asking || question.trim().length === 0 || members.length === 0"
            >
              {{ asking ? "检索中…" : "提问" }}
            </button>
          </div>
        </form>

        <div v-if="askError" class="alert alert--error alert--spaced" role="alert">
          <span class="alert__icon" aria-hidden="true">!</span>
          <div class="alert__body">{{ askError }}</div>
        </div>

        <div
          v-if="asking && !partial"
          class="card answer-card ask-loading-card skeleton-root"
          aria-busy="true"
        >
          <span class="visually-hidden">正在翻档案与原文…</span>
          <SkeletonLine width="64px" />
          <SkeletonLine width="92%" :height="16" />
          <SkeletonLine width="78%" :height="16" />
          <SkeletonLine width="40%" />
        </div>

        <article v-else-if="partial" class="card answer-card" aria-live="polite">
          <p class="answer-label">正在回答…</p>
          <p class="answer-text">{{ partial.answer }}</p>
          <p v-if="partial.note" class="answer-note">{{ partial.note }}</p>
        </article>

        <article v-else-if="answer" class="card answer-card">
          <div v-if="isEmergency" class="alert alert--danger alert--spaced" role="alert">
            <span class="alert__icon" aria-hidden="true">!</span>
            <div class="alert__body">
              先处理紧急情况：下面的用药与检查问题，等就医后再回来查。
            </div>
          </div>

          <p v-if="answer.context_note" class="answer-context">
            {{ answer.context_note }}
          </p>

          <p class="answer-label">
            {{ isRefusal ? "这些问题需要医生判断" : isNoAnswer ? "档案里没有找到" : "回答" }}
          </p>
          <p class="answer-text">
            <template v-for="(segment, index) in segments" :key="index">
              <span v-if="segment.type === 'text'">{{ segment.value }}</span>
              <button
                v-else
                class="cite-chip"
                :class="{ 'is-active': segment.handle === activeHandle }"
                type="button"
                :aria-label="`引用 ${segment.index}，共 ${citations.length} 条`"
                @click="pickByHandle(segment.handle)"
              >
                [{{ segment.index }}]
              </button>
            </template>
          </p>

          <p v-if="answer.note" class="answer-note">{{ answer.note }}</p>

          <section v-if="answer.series.length > 0" class="answer-series" aria-label="指标趋势">
            <h2 class="answer-series__title">趋势数据</h2>
            <article
              v-for="(group, index) in answer.series"
              :key="`${group.member_id ?? ''}-${group.analyte_name}-${group.unit ?? ''}-${index}`"
              class="answer-series__card"
            >
              <p class="answer-series__head">
                <span class="answer-series__name">
                  {{ group.member_name ? `${group.member_name} · ` : "" }}{{ group.analyte_name }}
                </span>
                <span class="tiny">{{ group.unit ?? "单位未标注" }}</span>
              </p>
              <TrendChart :series="group" />
              <table class="answer-series__table">
                <thead>
                  <tr>
                    <th scope="col">日期</th>
                    <th scope="col">结果</th>
                    <th scope="col">判定</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="point in group.points" :key="`${point.document_id}-${point.measured_at}`">
                    <td>{{ point.measured_at }}</td>
                    <td>
                      <button class="linkish" type="button" @click="openPoint(point.document_id, point.page_no)">
                        {{ point.value_text }}
                      </button>
                    </td>
                    <td>{{ point.flag === "high" ? "偏高" : point.flag === "low" ? "偏低" : point.flag === "normal" ? "正常" : "未判定" }}</td>
                  </tr>
                </tbody>
              </table>
            </article>
          </section>

          <div v-if="isNoAnswer" class="answer-actions">
            <button class="btn" type="button" @click="question = ''">换个问法</button>
            <RouterLink class="btn btn--primary" :to="{ name: 'documents' }">
              去导入相关报告
            </RouterLink>
          </div>

          <p v-if="answer.degraded && !isRefusal" class="answer-disclaimer">
            {{ answer.latency_ms }} ms · 本次回答未走完整模型链路{{ answer.note ? "（详见上方说明）" : "" }}
          </p>
          <p v-else-if="!isRefusal" class="answer-disclaimer">
            {{ answer.latency_ms }} ms · 向量检索 + 重排 + 模型生成
          </p>
        </article>

        <EmptyState
          v-else
          title="从一个具体问题开始"
          description="问指标数值、问报告结论、问医生写了什么。问题越具体，引用越准。"
        >
          <div class="suggestion-row">
            <button
              v-for="text in SUGGESTIONS"
              :key="text"
              class="suggestion"
              type="button"
              :disabled="members.length === 0"
              @click="useSuggestion(text)"
            >
              {{ text }}
            </button>
          </div>
        </EmptyState>
      </div>

      <aside class="card evidence-panel" aria-label="引用来源">
        <div class="evidence-panel__head">
          <h2>来源</h2>
          <span class="result-panel__count">{{ citations.length }}</span>
        </div>

        <p v-if="citations.length === 0" class="result-panel__empty">
          {{ isRefusal ? "拒答不引用档案原文。" : "这条回答没有引用来源。" }}
        </p>

        <ol v-else class="evidence-list">
          <li
            v-for="item in citations"
            :key="item.handle"
            class="evidence-item"
            :class="{ 'is-active': item.handle === activeHandle }"
            :data-citation="item.handle"
          >
            <button class="evidence-item__hit" type="button" @click="pickCitation(item)">
              <span class="evidence-item__title">
                [{{ item.handle.replace("S", "") }}]
                <template v-if="item.member_name">{{ item.member_name }} · </template>
                {{ item.title }}
                <template v-if="item.page_no"> · 第 {{ item.page_no }} 页</template>
                <span v-if="item.unconfirmed" class="badge badge--warn evidence-item__badge">
                  自动识别，未确认
                </span>
              </span>
              <span class="evidence-item__snippet">{{ item.snippet }}</span>
            </button>
            <button class="btn btn--ghost btn--sm" type="button" @click="openSource(item)">
              打开原文
            </button>
          </li>
        </ol>
      </aside>
    </div>
  </section>
</template>

<style scoped>
.ask-loading-card {
  display: grid;
  gap: 10px;
  align-content: start;
  min-height: 180px;
}

.answer-series {
  display: grid;
  gap: 12px;
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px solid var(--line);
}

.answer-series__title {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
}

.answer-series__card {
  display: grid;
  gap: 6px;
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: var(--surface);
}

.answer-series__head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  margin: 0;
}

.answer-series__name {
  font-size: 13px;
  font-weight: 600;
}

.answer-series__table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}

.answer-series__table th,
.answer-series__table td {
  padding: 4px 6px;
  border-bottom: 1px solid var(--line);
  text-align: left;
}

.answer-series__table th {
  font-weight: 600;
  color: var(--ink-3);
}

.answer-series__table tr:last-child td {
  border-bottom: 0;
}

.linkish {
  padding: 0;
  border: 0;
  background: none;
  color: var(--brand);
  font: inherit;
  text-decoration: underline;
  cursor: pointer;
}
</style>
