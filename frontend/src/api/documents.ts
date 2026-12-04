import { request } from "./client";
import type {
  DocumentDetail,
  DocumentList,
  DocumentQuery,
  DocumentSummary,
  DocumentUploadResult,
  LabResult,
} from "./types";

export function listDocuments(query: DocumentQuery = {}): Promise<DocumentList> {
  const params = new URLSearchParams();
  if (query.memberId) params.set("member_id", query.memberId);
  if (query.docType) params.set("doc_type", query.docType);
  if (query.from) params.set("from", query.from);
  if (query.to) params.set("to", query.to);
  if (query.q) params.set("q", query.q);
  if (query.page && query.page > 1) params.set("page", String(query.page));
  if (query.size) params.set("size", String(query.size));
  const suffix = params.size > 0 ? `?${params.toString()}` : "";
  return request<DocumentList>(`/documents${suffix}`);
}

export function listTrash(): Promise<DocumentSummary[]> {
  return request<DocumentSummary[]>("/documents/trash");
}

export function uploadDocument(memberId: string, file: File): Promise<DocumentUploadResult> {
  const form = new FormData();
  form.append("member_id", memberId);
  form.append("file", file);
  return request<DocumentUploadResult>("/documents", { method: "POST", body: form });
}

export function getDocument(id: string): Promise<DocumentDetail> {
  return request<DocumentDetail>(`/documents/${id}`);
}

export function patchResult(
  documentId: string,
  resultId: string,
  patch: Partial<
    Pick<
      LabResult,
      "analyte_name" | "value_text" | "unit" | "ref_low" | "ref_high" | "flag" | "review_status"
    >
  >,
): Promise<LabResult> {
  return request<LabResult>(`/documents/${documentId}/results/${resultId}`, {
    method: "PATCH",
    json: patch,
  });
}

export function confirmDocument(id: string): Promise<DocumentDetail> {
  return request<DocumentDetail>(`/documents/${id}/confirm`, { method: "POST" });
}

export function deleteDocument(id: string): Promise<void> {
  return request<void>(`/documents/${id}`, { method: "DELETE" });
}

export function restoreDocument(id: string): Promise<DocumentDetail> {
  return request<DocumentDetail>(`/documents/${id}/restore`, { method: "POST" });
}

export function purgeDocument(id: string): Promise<void> {
  return request<void>(`/documents/${id}/purge`, { method: "DELETE" });
}

export function documentFileUrl(id: string): string {
  return `/api/documents/${id}/file`;
}

export function documentPageUrl(id: string, pageNo: number): string {
  return `/api/documents/${id}/pages/${pageNo}.png`;
}
