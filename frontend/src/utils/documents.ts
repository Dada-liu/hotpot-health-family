import type { DocumentSummary } from "@/api/types";

export const DOC_TYPE_LABEL: Record<string, string> = {
  lab_report: "检验报告",
  exam_report: "检查报告",
  imaging_report: "影像报告",
  prescription: "处方",
  discharge_summary: "出院小结",
  outpatient_note: "门诊记录",
  invoice: "发票",
  billing: "费用清单",
  vaccine: "接种记录",
  other: "其他资料",
};

export function statusOf(doc: DocumentSummary): { label: string; tone: string } {
  if (doc.status === "failed") return { label: "解析失败", tone: "badge--danger" };
  if (doc.status === "needs_review") {
    return doc.error_code === "need_ocr"
      ? { label: "扫描件待识别", tone: "badge--warn" }
      : { label: "需要核对", tone: "badge--warn" };
  }
  if (doc.status !== "indexed") return { label: "处理中", tone: "badge--neutral" };
  if (doc.review_status === "pending") return { label: "待确认", tone: "badge--warn" };
  if (doc.review_status === "confirmed") return { label: "已入库", tone: "badge--brand" };
  return { label: "已入库", tone: "badge--neutral" };
}

export function titleOf(doc: DocumentSummary): string {
  const date = doc.doc_date ?? "未识别日期";
  return `${DOC_TYPE_LABEL[doc.doc_type] ?? "资料"} · ${date}`;
}

export function sizeText(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export const FLAG_LABEL: Record<string, string> = {
  high: "偏高",
  low: "偏低",
  normal: "正常",
  unknown: "未判定",
};
