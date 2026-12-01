import { request } from "./client";
import type { AskAnswer } from "./types";

export function askQuestion(memberId: string, question: string): Promise<AskAnswer> {
  return request<AskAnswer>("/qa/ask", {
    method: "POST",
    json: { member_id: memberId, question },
  });
}
