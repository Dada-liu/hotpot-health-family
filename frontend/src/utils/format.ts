import type { Member } from "@/api/types";

const SEX_LABEL: Record<Member["sex"], string> = {
  male: "男",
  female: "女",
  other: "其他",
  unknown: "未填",
};

export function sexLabel(sex: Member["sex"]): string {
  return SEX_LABEL[sex] ?? "未填";
}

/** 生日 → "42 岁"，缺生日返回 "年龄未填"。不精确到月，家庭场景够用。 */
export function ageLabel(birthDate: string | null): string {
  if (!birthDate) return "年龄未填";
  const born = new Date(`${birthDate}T00:00:00`);
  if (Number.isNaN(born.getTime())) return "年龄未填";
  const now = new Date();
  let age = now.getFullYear() - born.getFullYear();
  const monthDiff = now.getMonth() - born.getMonth();
  if (monthDiff < 0 || (monthDiff === 0 && now.getDate() < born.getDate())) age -= 1;
  if (age < 0) return "年龄未填";
  if (age === 0) return "未满 1 岁";
  return `${age} 岁`;
}

/** 头像圈里的字：中文取姓，英文取首字母。 */
export function initial(name: string): string {
  const trimmed = name.trim();
  if (!trimmed) return "?";
  const first = Array.from(trimmed)[0] ?? "?";
  return /[a-zA-Z]/.test(first) ? first.toUpperCase() : first;
}
