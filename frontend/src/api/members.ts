import { request } from "./client";
import type { Member, MemberOverview } from "./types";

export function listMembers(): Promise<Member[]> {
  return request<Member[]>("/members");
}

export function getMemberOverview(memberId: string): Promise<MemberOverview> {
  return request<MemberOverview>(`/members/${memberId}/overview`);
}
