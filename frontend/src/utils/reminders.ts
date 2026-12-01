import type { ReminderKind } from "@/api/types";

export const KIND_LABEL: Record<ReminderKind, string> = {
  medication: "用药",
  followup: "复诊",
  exam: "检查",
  vaccine: "疫苗",
  custom: "自定义",
};

const FREQ_TEXT: Record<string, string> = {
  DAILY: "天",
  WEEKLY: "周",
  MONTHLY: "月",
  YEARLY: "年",
};

/** 把 FREQ=WEEKLY;INTERVAL=2;COUNT=6 说成人话。读不懂就原样返回。 */
export function describeRrule(rrule: string): string {
  const parts = new Map(
    rrule
      .split(";")
      .map((item) => item.split("="))
      .filter((pair): pair is [string, string] => pair.length === 2)
      .map(([key, value]) => [key.trim().toUpperCase(), value.trim().toUpperCase()]),
  );
  const freq = FREQ_TEXT[parts.get("FREQ") ?? ""];
  if (!freq) return rrule;
  const interval = Number(parts.get("INTERVAL") ?? "1");
  const every = interval > 1 ? `每 ${interval} ${freq}` : `每${freq}`;
  const count = parts.get("COUNT");
  if (count) return `${every} 1 次，共 ${count} 次`;
  return `${every} 1 次`;
}

export function dueText(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}

export function toLocalInput(date: Date): string {
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(
    date.getHours(),
  )}:${pad(date.getMinutes())}`;
}
