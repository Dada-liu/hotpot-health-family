import { request } from "./client";
import type {
  HouseholdConfig,
  ReindexStatus,
  SectionStatus,
  SettingsSnapshot,
} from "./types";

export function getSettings(): Promise<SettingsSnapshot> {
  return request<SettingsSnapshot>("/settings/models");
}

export function saveSettings(
  revision: number,
  config: HouseholdConfig,
): Promise<SettingsSnapshot> {
  return request<SettingsSnapshot>("/settings/models", {
    method: "PUT",
    json: { revision, config },
  });
}

export function testSettings(
  sections: string[] | null,
  config?: HouseholdConfig,
): Promise<{ results: Record<string, SectionStatus> }> {
  return request<{ results: Record<string, SectionStatus> }>("/settings/models/test", {
    method: "POST",
    json: { sections, config: config ?? null },
  });
}

export function startReindex(): Promise<ReindexStatus> {
  return request<ReindexStatus>("/settings/models/reindex", { method: "POST" });
}

export function getReindexStatus(): Promise<ReindexStatus> {
  return request<ReindexStatus>("/settings/models/reindex");
}
