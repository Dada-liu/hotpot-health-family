import type { Member, User } from "@/api/types";

/**
 * 成员资料编辑权限（前端只做显隐，服务端仍强制校验）：
 * owner 可编辑任意成员；member 只能编辑自己；viewer 不可编辑。
 */
export function canEditMember(user: User | null, member: Member): boolean {
  if (!user) return false;
  if (user.role === "owner") return true;
  if (user.role === "member") return user.member_id === member.id;
  return false;
}
