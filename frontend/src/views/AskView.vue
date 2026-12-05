<script setup lang="ts">
import { computed, nextTick, onMounted, reactive, ref } from "vue";
import { useRouter } from "vue-router";
import { ApiError, request } from "@/api/client";
import { askQuestion, askQuestionStream } from "@/api/qa";
import type { AnalyteSeries, AskAnswer, Citation, Member } from "@/api/types";
import SkeletonLine from "@/components/skeletons/SkeletonLine.vue";
import TrendChart from "@/components/TrendChart.vue";

const router = useRouter();

interface Turn {
  id: string;
  role: "user" | "assistant";
  text: string;
  status: "streaming" | "done" | "error";
  intent: string;
  citations: Citation[];
  note: string | null;
  risk: string | null;
  contextNote: string | null;
  degraded: boolean;
  latencyMs: number;
  series: AnalyteSeries[];
  dataOpen: boolean;
  sourcesOpen: boolean;
  activeHandle: string | null;
  error: string;
}

const members = ref<Member[]>([]);
const memberId = ref("");
const scope = ref<"self" | "all">("self");
const loadingMembers = ref(true);
const loadError = ref("");

const question = ref("");
const asking = ref(false);
const conversationId = ref<string | null>(null);
const turns = ref<Turn[]>([]);
const logEl = ref<HTMLElement | null>(null);
const stickToBottom = ref(true);

const SUGGESTIONS = [
  "最近一次总胆固醇是多少？",
  "血糖有没有偏高？",
  "医生对饮食有什么建议？",
];

const currentMember = computed(() => members.value.find((item) => item.id === memberId.value));
const scopeLabel = computed(() =>
  scope.value === "all" ? "全家" : currentMember.value ? `「${currentMember.value.name}」` : "",
);
const hasTurns = computed(() => turns.value.length > 0);

type Segment = { type: "text"; value: string } | { type: "cite"; handle: string; index: number };

function segmentsOf(text: string): Segment[] {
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
}

function isRefusal(turn: Turn): boolean {
  return Boolean(turn.risk && turn.risk !== "none");
}

function isNoAnswer(turn: Turn): boolean {
  return turn.intent === "no_answer";
}

function label(turn: Turn): string {
  if (isRefusal(turn)) return "这些问题需要医生判断";
  if (isNoAnswer(turn)) return "档案里没有找到";
  return "回答";
}

// 回答链路说明：结构化问答是直接查库，不走模型，文案不能写成“模型生成”
function pathLabel(turn: Turn): string {
  if (turn.degraded) return "本次未走完整模型链路";
  if (turn.intent === "structured") return "按指标直接查库整理，未经模型改写";
  return "检索 + 重排 + 模型生成";
}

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

function resetThread() {
  turns.value = [];
  conversationId.value = null;
  question.value = "";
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

let seq = 0;
function newTurn(role: Turn["role"], text: string): Turn {
  seq += 1;
  return reactive({
    id: `${role}-${Date.now()}-${seq}`,
    role,
    text,
    status: role === "user" ? "done" : "streaming",
    intent: "",
    citations: [],
    note: null,
    risk: null,
    contextNote: null,
    degraded: false,
    latencyMs: 0,
    series: [],
    dataOpen: false,
    sourcesOpen: false,
    activeHandle: null,
    error: "",
  }) as Turn;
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

function onLogScroll() {
  const el = logEl.value;
  if (!el) return;
  stickToBottom.value = el.scrollHeight - el.scrollTop - el.clientHeight < 120;
}

async function scrollToBottom(force = false) {
  if (!force && !stickToBottom.value) return;
  await nextTick();
  const el = logEl.value;
  if (el) el.scrollTop = el.scrollHeight;
}

function applyResult(turn: Turn, answer: AskAnswer) {
  turn.text = answer.answer || turn.text;
  turn.intent = answer.intent;
  turn.citations = answer.citations;
  turn.note = answer.note;
  turn.risk = answer.risk;
  turn.contextNote = answer.context_note;
  turn.degraded = answer.degraded;
  turn.latencyMs = answer.latency_ms;
  turn.series = answer.series;
  turn.status = "done";
  conversationId.value = answer.conversation_id;
}

async function send(textOverride?: string) {
  const text = (textOverride ?? question.value).trim();
  if (!text || asking.value) return;
  if (scope.value === "self" && !memberId.value) return;

  question.value = "";
  const userTurn = newTurn("user", text);
  const reply = newTurn("assistant", "");
  turns.value.push(userTurn, reply);
  asking.value = true;
  stickToBottom.value = true;
  void scrollToBottom(true);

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
        reply.intent = String(data.intent ?? "");
      } else if (event === "evidence") {
        const handles = (data.handles as Record<string, unknown>[] | undefined) ?? [];
        reply.citations = handles.map(asCitation);
      } else if (event === "token") {
        reply.text += String(data.text ?? "");
        void scrollToBottom();
      } else if (event === "reset") {
        reply.text = String(data.text ?? "");
        void scrollToBottom();
      } else if (event === "warning") {
        reply.note = String(data.message ?? "");
      } else if (event === "error") {
        streamError = String(data.message ?? "回答生成失败");
      } else if (event === "done" && data.result) {
        applyResult(reply, data.result as AskAnswer);
      }
    });
    if (streamError) throw new ApiError("stream_failed", streamError, 500);
    if (reply.status === "streaming") {
      // 浏览器不支持流式或流被中断：退回一次性 JSON
      const answer = await askQuestion(text, options);
      applyResult(reply, answer);
    }
  } catch (err) {
    reply.status = "error";
    reply.error = err instanceof ApiError ? err.message : "提问失败，检查网络后再试一次";
  } finally {
    asking.value = false;
    void scrollToBottom();
  }
}

function useSuggestion(text: string) {
  void send(text);
}

async function focusCitation(turn: Turn, handle: string) {
  turn.sourcesOpen = true;
  turn.activeHandle = handle;
  await nextTick();
  document
    .querySelector(`[data-cite="${turn.id}-${handle}"]`)
    ?.scrollIntoView({ block: "nearest", behavior: "smooth" });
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
    void send();
  }
}

onMounted(loadMembers);
</script>

<template>
  <section class="page-shell chat-page">
    <div class="page-head">
      <div>
        <h1>问答</h1>
        <p class="page-head__desc">
          回答只基于已导入的报告，每句都标出来源；可以接着上一轮追问。
        </p>
      </div>
      <div class="page-head__actions">
        <button class="btn" type="button" :disabled="!hasTurns || asking" @click="resetThread">
          新对话
        </button>
      </div>
    </div>

    <div v-if="loadError" class="alert alert--error" role="alert">
      <span class="alert__icon" aria-hidden="true">!</span>
      <div class="alert__body">{{ loadError }}</div>
      <button class="btn btn--sm alert__action" type="button" @click="loadMembers">重试</button>
    </div>

    <div class="chat">
      <div ref="logEl" class="chat__log" role="log" aria-live="polite" @scroll="onLogScroll">
        <div v-if="!hasTurns" class="chat__intro">
          <p class="chat__intro-title">问{{ scopeLabel || "档案" }}里的任何事</p>
          <p class="chat__intro-desc">
            指标数值、报告结论、医生写了什么都可以问；一次没问清，可以接着追问「它的参考范围呢」。
          </p>
          <div class="chat__suggestions">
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
        </div>

        <article v-for="turn in turns" :key="turn.id" class="turn" :class="`turn--${turn.role}`">
          <div class="turn__avatar" aria-hidden="true">{{ turn.role === "user" ? "我" : "问" }}</div>
          <div class="turn__body">
            <div v-if="turn.role === 'user'" class="turn__bubble turn__bubble--user">
              {{ turn.text }}
            </div>

            <div v-else class="turn__bubble">
              <div
                v-if="turn.risk === 'emergency'"
                class="alert alert--danger turn__alert"
                role="alert"
              >
                <span class="alert__icon" aria-hidden="true">!</span>
                <div class="alert__body">
                  先处理紧急情况：下面的用药与检查问题，等就医后再回来查。
                </div>
              </div>

              <p v-if="turn.contextNote" class="turn__context">{{ turn.contextNote }}</p>

              <p v-if="turn.status === 'streaming' && !turn.text" class="turn__pending">
                正在翻档案与原文…
              </p>

              <template v-else>
                <p class="turn__label">{{ label(turn) }}</p>
                <p class="turn__text">
                  <template v-for="(segment, index) in segmentsOf(turn.text)" :key="index">
                    <span v-if="segment.type === 'text'">{{ segment.value }}</span>
                    <button
                      v-else
                      class="cite-chip"
                      :class="{ 'is-active': segment.handle === turn.activeHandle }"
                      type="button"
                      :aria-label="`引用 ${segment.index}，共 ${turn.citations.length} 条`"
                      @click="focusCitation(turn, segment.handle)"
                    >
                      [{{ segment.index }}]
                    </button>
                  </template>
                </p>

                <p v-if="turn.note" class="turn__note">{{ turn.note }}</p>

                <div v-if="turn.series.length > 0" class="turn__series">
                  <article
                    v-for="(group, index) in turn.series"
                    :key="`${group.member_id ?? ''}-${group.analyte_name}-${group.unit ?? ''}-${index}`"
                    class="turn__series-card"
                  >
                    <p v-if="group.member_name" class="turn__series-head">
                      <span class="turn__series-name">{{ group.member_name }}</span>
                    </p>
                    <TrendChart :series="group" />
                    <button
                      class="turn__series-toggle"
                      type="button"
                      :aria-expanded="turn.dataOpen"
                      @click="turn.dataOpen = !turn.dataOpen"
                    >
                      {{ turn.dataOpen ? "收起数据表" : "查看数据表" }}
                      <span
                        class="turn__caret"
                        :class="{ 'is-open': turn.dataOpen }"
                        aria-hidden="true"
                      ></span>
                    </button>
                    <table v-if="turn.dataOpen" class="turn__series-table">
                      <thead>
                        <tr>
                          <th scope="col">日期</th>
                          <th scope="col">结果</th>
                          <th scope="col">判定</th>
                        </tr>
                      </thead>
                      <tbody>
                        <tr
                          v-for="point in group.points"
                          :key="`${point.document_id}-${point.measured_at}`"
                        >
                          <td>{{ point.measured_at }}</td>
                          <td>
                            <button
                              class="linkish"
                              type="button"
                              @click="openPoint(point.document_id, point.page_no)"
                            >
                              {{ point.value_text }}
                            </button>
                          </td>
                          <td>
                            {{
                              point.flag === "high"
                                ? "偏高"
                                : point.flag === "low"
                                  ? "偏低"
                                  : point.flag === "normal"
                                    ? "正常"
                                    : "未判定"
                            }}
                          </td>
                        </tr>
                      </tbody>
                    </table>
                  </article>
                </div>

                <div v-if="isNoAnswer(turn)" class="turn__actions">
                  <RouterLink class="btn btn--sm" :to="{ name: 'documents' }">
                    去导入相关报告
                  </RouterLink>
                </div>

                <div v-if="turn.citations.length > 0" class="turn__sources">
                  <button
                    class="turn__sources-toggle"
                    type="button"
                    :aria-expanded="turn.sourcesOpen"
                    @click="turn.sourcesOpen = !turn.sourcesOpen"
                  >
                    来源 {{ turn.citations.length }} 条
                    <span
                      class="turn__caret"
                      :class="{ 'is-open': turn.sourcesOpen }"
                      aria-hidden="true"
                    ></span>
                  </button>
                  <ol v-if="turn.sourcesOpen" class="turn__source-list">
                    <li
                      v-for="item in turn.citations"
                      :key="item.handle"
                      class="turn__source"
                      :class="{ 'is-active': turn.activeHandle === item.handle }"
                      :data-cite="`${turn.id}-${item.handle}`"
                    >
                      <button
                        class="turn__source-main"
                        type="button"
                        @click="focusCitation(turn, item.handle)"
                      >
                        <span class="turn__source-title">
                          [{{ item.handle.replace("S", "") }}]
                          <template v-if="item.member_name">{{ item.member_name }} · </template>
                          {{ item.title }}
                          <template v-if="item.page_no"> · 第 {{ item.page_no }} 页</template>
                          <span v-if="item.unconfirmed" class="badge badge--warn">
                            自动识别，未确认
                          </span>
                        </span>
                        <span class="turn__source-snippet">{{ item.snippet }}</span>
                      </button>
                      <button class="btn btn--ghost btn--sm" type="button" @click="openSource(item)">
                        打开原文
                      </button>
                    </li>
                  </ol>
                </div>

                <p v-if="turn.error" class="turn__error" role="alert">{{ turn.error }}</p>
                <p v-else-if="turn.status === 'done' && !isRefusal(turn)" class="turn__meta">
                  {{ turn.latencyMs }} ms · {{ pathLabel(turn) }}
                </p>
              </template>
            </div>
          </div>
        </article>
      </div>

      <form class="composer" @submit.prevent="send()">
        <div class="composer__meta">
          <template v-if="loadingMembers">
            <SkeletonLine width="180px" />
          </template>
          <template v-else>
            <div class="member-switch" role="group" aria-label="选择提问对象">
              <button
                v-for="item in members"
                :key="item.id"
                class="member-chip member-chip--sm"
                :class="{ 'is-active': scope === 'self' && item.id === memberId }"
                type="button"
                :disabled="asking"
                @click="switchMember(item.id)"
              >
                {{ item.name }}
              </button>
              <button
                v-if="members.length > 1"
                class="member-chip member-chip--sm"
                :class="{ 'is-active': scope === 'all' }"
                type="button"
                :disabled="asking"
                @click="switchAll"
              >
                全家
              </button>
            </div>
            <span class="composer__hint">切换成员会开新对话</span>
          </template>
        </div>

        <div class="composer__box">
          <textarea
            id="ask-input"
            v-model="question"
            class="input composer__input"
            rows="1"
            maxlength="500"
            :placeholder="`想问${scopeLabel}什么？Enter 发送，Shift + Enter 换行`"
            :disabled="asking || members.length === 0"
            @keydown="onKeydown"
          ></textarea>
          <button
            class="composer__send"
            type="submit"
            aria-label="发送"
            :disabled="asking || question.trim().length === 0 || members.length === 0"
          >
            <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
              <path
                d="M4 12h13M12 5l7 7-7 7"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
            </svg>
          </button>
        </div>
        <p class="composer__foot">回答来自你导入的报告，不构成诊断或治疗建议。</p>
      </form>
    </div>
  </section>
</template>

<style scoped>
.chat-page {
  display: flex;
  flex-direction: column;
  height: calc(100dvh - 68px);
  min-height: 480px;
}

.chat {
  display: flex;
  flex: 1 1 auto;
  flex-direction: column;
  min-height: 0;
}

.chat__log {
  flex: 1 1 auto;
  min-height: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
  padding: 4px 4px 8px;
}

.chat__intro {
  display: grid;
  gap: 10px;
  max-width: 640px;
  margin: 24px auto 0;
  justify-items: start;
}

.chat__intro-title {
  font-size: 18px;
  font-weight: 600;
}

.chat__intro-desc {
  font-size: 14px;
  line-height: 1.6;
  color: var(--ink-2);
}

.chat__suggestions {
  display: grid;
  gap: 8px;
  margin-top: 4px;
}

.turn {
  display: flex;
  gap: 10px;
  padding: 10px 0;
}

.turn--user {
  flex-direction: row-reverse;
}

.turn__avatar {
  display: grid;
  flex: 0 0 auto;
  place-items: center;
  width: 30px;
  height: 30px;
  border-radius: 50%;
  background: var(--brand-weak);
  color: var(--brand);
  font-size: 13px;
  font-weight: 500;
}

.turn--user .turn__avatar {
  background: var(--line);
  color: var(--ink-2);
}

.turn__body {
  min-width: 0;
  max-width: min(760px, 100%);
}

.turn--user .turn__body {
  display: flex;
  justify-content: flex-end;
}

.turn__bubble {
  padding: 12px 14px;
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--surface);
  box-shadow: var(--shadow-card);
}

.turn__bubble--user {
  max-width: 560px;
  border-color: var(--brand);
  background: var(--brand-weak);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.turn__alert {
  margin: 0 0 10px;
}

.turn__context {
  margin: 0 0 8px;
  font-size: 13px;
  color: var(--ink-3);
}

.turn__pending {
  margin: 0;
  font-size: 14px;
  color: var(--ink-3);
}

.turn__label {
  margin: 0 0 6px;
  font-size: 13px;
  font-weight: 500;
  color: var(--ink-3);
}

.turn__text {
  margin: 0;
  font-size: 16px;
  line-height: 1.7;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.turn__note {
  margin: 10px 0 0;
  font-size: 13px;
  line-height: 1.6;
  color: var(--ink-2);
}

.turn__series {
  display: grid;
  gap: 12px;
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px solid var(--line);
}

.turn__series-card {
  display: grid;
  gap: 6px;
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: var(--bg);
}

.turn__series-toggle {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  justify-self: start;
  min-height: 30px;
  padding: 0 6px;
  border: 0;
  border-radius: var(--radius-sm);
  background: none;
  color: var(--brand);
  font: inherit;
  font-size: 13px;
  cursor: pointer;
}

.turn__series-toggle:hover {
  background: var(--brand-weak);
}

.turn__series-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}

.turn__series-name {
  font-size: 13px;
  font-weight: 600;
}

.turn__series-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}

.turn__series-table th,
.turn__series-table td {
  padding: 4px 6px;
  border-bottom: 1px solid var(--line);
  text-align: left;
}

.turn__series-table th {
  font-weight: 600;
  color: var(--ink-3);
}

.turn__series-table tr:last-child td {
  border-bottom: 0;
}

.turn__actions {
  display: flex;
  gap: 8px;
  margin-top: 10px;
}

.turn__sources {
  margin-top: 10px;
  padding-top: 8px;
  border-top: 1px solid var(--line);
}

.turn__sources-toggle {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 32px;
  padding: 0 6px;
  border: 0;
  border-radius: var(--radius-sm);
  background: none;
  color: var(--brand);
  font: inherit;
  font-size: 13px;
  cursor: pointer;
}

.turn__sources-toggle:hover {
  background: var(--brand-weak);
}

.turn__caret {
  width: 0;
  height: 0;
  border-top: 5px solid currentColor;
  border-right: 4px solid transparent;
  border-left: 4px solid transparent;
  transition: transform 0.15s ease;
}

.turn__caret.is-open {
  transform: rotate(180deg);
}

.turn__source-list {
  display: grid;
  gap: 8px;
  margin: 8px 0 0;
  padding: 0;
  list-style: none;
}

.turn__source {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 8px 10px;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: var(--bg);
}

.turn__source.is-active {
  border-color: var(--brand);
  background: var(--brand-weak);
}

.turn__source-main {
  display: grid;
  flex: 1 1 auto;
  gap: 3px;
  min-width: 0;
  padding: 0;
  border: 0;
  background: none;
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
}

.turn__source-title {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  font-size: 13px;
  font-weight: 500;
}

.turn__source-snippet {
  font-size: 12px;
  line-height: 1.5;
  color: var(--ink-2);
}

.turn__error {
  margin: 8px 0 0;
  font-size: 13px;
  color: var(--danger);
}

.turn__meta {
  margin: 8px 0 0;
  font-size: 12px;
  color: var(--ink-3);
}

.member-chip--sm {
  min-height: 32px;
  padding: 0 12px;
  font-size: 13px;
}

.composer {
  flex: 0 0 auto;
  padding-top: 10px;
}

.composer__meta {
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: 32px;
  margin-bottom: 6px;
}

.composer__hint {
  font-size: 12px;
  color: var(--ink-3);
}

.composer__box {
  position: relative;
  display: flex;
  align-items: flex-end;
  gap: 8px;
  padding: 8px 8px 8px 12px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-md);
  background: var(--surface);
  box-shadow: var(--shadow-card);
}

.composer__box:focus-within {
  border-color: var(--brand);
}

.composer__input {
  flex: 1 1 auto;
  min-height: 40px;
  max-height: 160px;
  padding: 8px 0;
  border: 0;
  background: transparent;
  resize: vertical;
}

.composer__input:focus-visible {
  outline: none;
}

.composer__send {
  display: grid;
  flex: 0 0 auto;
  place-items: center;
  width: 40px;
  height: 40px;
  border: 0;
  border-radius: var(--radius-sm);
  background: var(--brand);
  color: #fff;
  cursor: pointer;
}

.composer__send:hover:not(:disabled) {
  background: var(--brand-hover);
}

.composer__send:disabled {
  background: var(--line-strong);
  color: var(--ink-3);
  cursor: not-allowed;
}

.composer__foot {
  margin: 6px 0 0;
  font-size: 12px;
  color: var(--ink-3);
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

@media (max-width: 960px) {
  .chat-page {
    height: calc(100dvh - 56px);
  }

  .turn__body {
    max-width: 100%;
  }
}
</style>
