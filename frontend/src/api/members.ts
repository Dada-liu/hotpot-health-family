import { request } from "./client";
import type { Member, MemberOverview, MemberPatch } from "./types";

export function listMembers(): Promise<Member[]> {
  return request<Member[]>("/members");
}

export function updateMember(memberId: string, payload: MemberPatch): Promise<Member> {
  return request<Member>(`/members/${memberId}`, { method: "PATCH", json: payload });
}

export function getMemberOverview(memberId: string): Promise<MemberOverview> {
  return request<MemberOverview>(`/members/${memberId}/overview`);
}
