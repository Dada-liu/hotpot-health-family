import { ApiError, csrfToken, request } from "./client";
import type { ApiErrorBody, AskAnswer } from "./types";

export interface AskOptions {
  memberId?: string | null;
  scope?: "self" | "all";
  conversationId?: string | null;
}

function payload(question: string, options: AskOptions) {
  return {
    member_id: options.memberId ?? null,
    member_scope: options.scope ?? "self",
    question,
    conversation_id: options.conversationId ?? null,
  };
}

export function askQuestion(question: string, options: AskOptions = {}): Promise<AskAnswer> {
  return request<AskAnswer>("/qa/ask", {
    method: "POST",
    json: payload(question, options),
  });
}

export async function askQuestionStream(
  question: string,
  options: AskOptions,
  onEvent: (event: string, data: unknown) => void,
): Promise<void> {
  const response = await fetch("/api/qa/ask/stream", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": csrfToken(),
    },
    credentials: "same-origin",
    body: JSON.stringify(payload(question, options)),
  });

  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as ApiErrorBody | null;
    throw new ApiError(
      body?.error.code ?? "internal_error",
      body?.error.message ?? `请求失败（${response.status}）`,
      response.status,
    );
  }
  if (!response.body) {
    throw new ApiError("stream_unsupported", "当前浏览器不支持流式回答", 500);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let boundary = buffer.indexOf("\n\n");
    while (boundary >= 0) {
      const block = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);
      let event = "message";
      let data = "";
      for (const line of block.split("\n")) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        else if (line.startsWith("data:")) data += line.slice(5).trim();
      }
      if (data) {
        try {
          onEvent(event, JSON.parse(data));
        } catch {
          onEvent(event, data);
        }
      }
      boundary = buffer.indexOf("\n\n");
    }
  }
}
