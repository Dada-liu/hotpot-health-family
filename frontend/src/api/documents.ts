import { request } from "./client";
import type { DocumentDetail, DocumentSummary, DocumentUploadResult, LabResult } from "./types";

export function listDocuments(memberId?: string): Promise<DocumentSummary[]> {
  const query = memberId ? `?member_id=${encodeURIComponent(memberId)}` : "";
  return request<DocumentSummary[]>(`/documents${query}`);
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
  patch: Partial<Pick<LabResult, "analyte_name" | "value_text" | "unit" | "ref_low" | "ref_high" | "flag">>,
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

export function documentFileUrl(id: string): string {
  return `/api/documents/${id}/file`;
}

export function documentPageUrl(id: string, pageNo: number): string {
  return `/api/documents/${id}/pages/${pageNo}.png`;
}
