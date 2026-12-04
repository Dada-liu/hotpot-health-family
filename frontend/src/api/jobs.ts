import { request } from "./client";
import type { JobStatus } from "./types";

export function getJob(id: string): Promise<JobStatus> {
  return request<JobStatus>(`/jobs/${id}`);
}

export async function waitForJob(
  id: string,
  options: { intervalMs?: number; timeoutMs?: number } = {},
): Promise<JobStatus> {
  const interval = options.intervalMs ?? 700;
  const deadline = Date.now() + (options.timeoutMs ?? 90_000);
  for (;;) {
    const job = await getJob(id);
    if (job.status === "succeeded" || job.status === "failed") return job;
    if (Date.now() > deadline) return job;
    await new Promise((resolve) => setTimeout(resolve, interval));
  }
}
