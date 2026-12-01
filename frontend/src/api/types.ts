export interface Member {
  id: string;
  name: string;
  relation: string;
  sex: "male" | "female" | "other" | "unknown";
  birth_date: string | null;
  aliases: string[];
  is_minor: boolean;
  note: string | null;
  created_at: string;
}

export interface User {
  id: string;
  household_id: string;
  email: string;
  role: "owner" | "member" | "viewer";
  member_id: string | null;
}

export interface ApiErrorBody {
  error: { code: string; message: string; request_id?: string; details?: unknown };
}
