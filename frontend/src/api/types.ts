export interface Member {
  id: string;
  name: string;
  relation: string;
  sex: "male" | "female" | "other" | "unknown";
  birth_date: string | null;
  aliases: string[];
  is_minor: boolean;
  note: string | null;
  created_at: string;
}

/** 新建成员的请求体（POST /api/members）。 */
export interface MemberCreate {
  name: string;
  relation: string;
  sex: Member["sex"];
  birth_date: string | null;
  aliases: string[];
  is_minor: boolean;
  note: string | null;
}

/** 编辑成员的请求体（PATCH /api/members/{id}），字段全可选。 */
export type MemberPatch = Partial<MemberCreate>;

export interface User {
  id: string;
  household_id: string;
  email: string;
  role: "owner" | "member" | "viewer";
  member_id: string | null;
}

export interface ApiErrorBody {
  error: { code: string; message: string; request_id?: string; details?: unknown };
}

/* ---------- M1：文档与指标 ---------- */

export type DocType =
  | "lab_report"
  | "exam_report"
  | "imaging_report"
  | "prescription"
  | "discharge_summary"
  | "outpatient_note"
  | "invoice"
  | "billing"
  | "vaccine"
  | "other";

export type DocStatus =
  | "uploaded"
  | "parsing"
  | "parsed"
  | "indexing"
  | "indexed"
  | "needs_review"
  | "failed";

export interface DocumentSummary {
  id: string;
  member_id: string;
  doc_type: DocType;
  status: DocStatus;
  review_status: "none" | "pending" | "confirmed";
  doc_date: string | null;
  org: string | null;
  page_count: number | null;
  file_size: number;
  mime: string;
  error_code: string | null;
  created_at: string;
}

export interface LabResult {
  id: string;
  document_id: string;
  analyte_name: string;
  value_text: string;
  value_num: number | null;
  unit: string | null;
  ref_low: number | null;
  ref_high: number | null;
  flag: "high" | "low" | "normal" | "unknown";
  measured_at: string | null;
  page_no: number;
  bbox: number[] | null;
  confidence: number;
  review_status: "pending" | "confirmed" | "rejected";
  confirmed_by: string | null;
  confirmed_at: string | null;
  original_value: Record<string, unknown> | null;
}

export interface DocumentPage {
  page_no: number;
  width_pt: number;
  height_pt: number;
}

export interface DocumentDetail {
  document: DocumentSummary;
  pages: DocumentPage[];
  results: LabResult[];
  pending_count: number;
}

export interface DocumentUploadResult {
  document_id: string;
  status: DocStatus;
  duplicate: boolean;
  document: DocumentSummary;
  job_id?: string | null;
}

export interface JobStatus {
  id: string;
  kind: string;
  status: "queued" | "running" | "succeeded" | "failed";
  attempts: number;
  max_attempts: number;
  error_code: string | null;
  document_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentList {
  items: DocumentSummary[];
  total: number;
  page: number;
  size: number;
}

export interface DocumentQuery {
  memberId?: string;
  docType?: string;
  from?: string;
  to?: string;
  q?: string;
  page?: number;
  size?: number;
}

/* ---------- M1：问答 ---------- */

export interface Citation {
  handle: string;
  kind: "chunk" | "lab";
  document_id: string;
  page_no: number | null;
  bbox: number[] | null;
  title: string;
  snippet: string;
  unconfirmed: boolean;
  member_name: string | null;
}

export interface AskAnswer {
  intent: "structured" | "narrative" | "no_answer" | "refuse_emergency" | string;
  answer: string;
  citations: Citation[];
  risk: string | null;
  note: string | null;
  degraded: boolean;
  latency_ms: number;
  conversation_id: string | null;
  context_note: string | null;
  member_scope: "self" | "all";
  series: AnalyteSeries[];
}

/* ---------- M2：提醒 ---------- */

export type ReminderKind = "medication" | "followup" | "exam" | "vaccine" | "custom";
export type ReminderStatus = "proposed" | "active" | "paused" | "ended";

export interface Reminder {
  id: string;
  member_id: string;
  kind: ReminderKind;
  title: string;
  detail: string | null;
  rrule: string;
  dtstart: string;
  timezone: string;
  status: ReminderStatus;
  source: "user" | "agent";
  source_document_id: string | null;
  next_due: string[];
  created_at: string;
}

export interface ReminderCreate {
  member_id: string;
  kind: ReminderKind;
  title: string;
  detail: string | null;
  rrule: string;
  dtstart: string;
  timezone: string;
}

export interface NotificationItem {
  occurrence_id: string;
  reminder_id: string;
  title: string;
  kind: ReminderKind;
  member_id: string;
  member_name: string;
  due_at: string;
  status: "pending" | "sent" | "done" | "skipped" | "snoozed" | "missed" | "failed";
  read_at: string | null;
}

export interface NotificationFeed {
  unread: number;
  items: NotificationItem[];
}

/* ---------- M2：健康概览 ---------- */

export interface LatestValue {
  analyte_id: string | null;
  analyte_name: string;
  value_text: string;
  value_num: number | null;
  unit: string | null;
  ref_low: number | null;
  ref_high: number | null;
  flag: "high" | "low" | "normal" | "unknown";
  measured_at: string | null;
  document_id: string;
  page_no: number;
}

export interface SeriesPoint {
  measured_at: string;
  value_num: number;
  value_text: string;
  flag: "high" | "low" | "normal" | "unknown";
  document_id: string;
  page_no?: number | null;
}

export interface AnalyteSeries {
  analyte_id: string;
  analyte_name: string;
  unit: string | null;
  ref_low: number | null;
  ref_high: number | null;
  member_id?: string | null;
  member_name?: string | null;
  points: SeriesPoint[];
}

export interface TimelineItem {
  document_id: string;
  doc_type: string;
  doc_date: string | null;
  org: string | null;
  status: string;
  review_status: "none" | "pending" | "confirmed";
}

export interface MemberOverview {
  member_id: string;
  name: string;
  latest: LatestValue[];
  series: AnalyteSeries[];
  timeline: TimelineItem[];
  document_count: number;
  pending_count: number;
}

// ---------- M4：设置 ----------

export interface EmbedSettings {
  base_url: string;
  model: string;
  timeout_s: number;
  batch_size: number;
  dim: 1024;
}

export interface RerankSettings {
  enabled: boolean;
  base_url: string;
  model: string;
  timeout_s: number;
  top_n: number;
  candidate_k: number;
}

export interface LlmSettings {
  base_url: string;
  model: string;
  temperature: number;
  timeout_s: number;
}

export interface OcrSettings {
  enabled: boolean;
  min_text_chars: number;
  dpi: number;
  engine: "rapidocr";
}

export interface RetrievalSettings {
  dense_k: number;
  lexical_k: number;
  rrf_k: number;
  final_k: number;
}

export interface HouseholdConfig {
  embed: EmbedSettings;
  rerank: RerankSettings;
  llm: LlmSettings;
  ocr: OcrSettings;
  retrieval: RetrievalSettings;
}

export type SettingsSection = keyof HouseholdConfig;

export interface SectionStatus {
  ok: boolean;
  latency_ms: number;
  detail: string;
  model: string | null;
  dim: number | null;
}

export interface ReindexStatus {
  state: "idle" | "running" | "done" | "failed";
  total: number;
  done: number;
  error: string | null;
}

export interface SettingsSnapshot {
  revision: number;
  updated_at: string | null;
  updated_by: string | null;
  allow_external: boolean;
  config: HouseholdConfig;
  defaults: HouseholdConfig;
  sources: Record<string, "db" | "default">;
  health: Record<string, SectionStatus>;
  embed_stale_chunks: number;
  reindex: ReindexStatus;
}
