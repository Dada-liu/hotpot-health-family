import { request } from "./client";
import type {
  NotificationFeed,
  NotificationItem,
  Reminder,
  ReminderCreate,
} from "./types";

export function listReminders(memberId?: string): Promise<Reminder[]> {
  const query = memberId ? `?member_id=${encodeURIComponent(memberId)}` : "";
  return request<Reminder[]>(`/reminders${query}`);
}

export function createReminder(payload: ReminderCreate): Promise<Reminder> {
  return request<Reminder>("/reminders", { method: "POST", json: payload });
}

export function patchReminder(
  id: string,
  payload: { status?: "active" | "paused" | "ended"; title?: string },
): Promise<Reminder> {
  return request<Reminder>(`/reminders/${id}`, { method: "PATCH", json: payload });
}

export function deleteReminder(id: string): Promise<void> {
  return request<void>(`/reminders/${id}`, { method: "DELETE" });
}

export function listNotifications(unreadOnly = true): Promise<NotificationFeed> {
  return request<NotificationFeed>(`/notifications?unread_only=${unreadOnly ? "true" : "false"}`);
}

export function actOnOccurrence(
  occurrenceId: string,
  action: "done" | "skip" | "snooze",
  minutes = 60,
): Promise<NotificationItem> {
  return request<NotificationItem>(`/occurrences/${occurrenceId}/action`, {
    method: "POST",
    json: { action, minutes },
  });
}

export function markNotificationRead(occurrenceId: string): Promise<void> {
  return request<void>(`/notifications/${occurrenceId}/read`, { method: "POST" });
}
