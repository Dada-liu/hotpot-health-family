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
}

export interface AskAnswer {
  intent: "structured" | "narrative" | "no_answer" | "refuse_emergency" | string;
  answer: string;
  citations: Citation[];
  risk: string | null;
  note: string | null;
  degraded: boolean;
  latency_ms: number;
}
