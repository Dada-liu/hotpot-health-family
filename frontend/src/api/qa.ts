import { request } from "./client";
import type { AskAnswer } from "./types";

export interface AskOptions {
  memberId?: string | null;
  scope?: "self" | "all";
  conversationId?: string | null;
}

export function askQuestion(question: string, options: AskOptions = {}): Promise<AskAnswer> {
  return request<AskAnswer>("/qa/ask", {
    method: "POST",
    json: {
      member_id: options.memberId ?? null,
      member_scope: options.scope ?? "self",
      question,
      conversation_id: options.conversationId ?? null,
    },
  });
}
