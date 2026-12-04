import { defineStore } from "pinia";
import { ApiError, request } from "@/api/client";
import type { User } from "@/api/types";

interface AuthResponse {
  user: User;
  csrf_token: string;
}

interface State {
  user: User | null;
  ready: boolean;
}

export const useSessionStore = defineStore("session", {
  state: (): State => ({ user: null, ready: false }),
  getters: {
    isAuthed: (state) => state.user !== null,
    isOwner: (state) => state.user?.role === "owner",
    isViewer: (state) => state.user?.role === "viewer",
  },
  actions: {
    async restore() {
      try {
        this.user = await request<User>("/auth/me");
      } catch (error) {
        if (!(error instanceof ApiError && error.status === 401)) throw error;
        this.user = null;
      } finally {
        this.ready = true;
      }
    },
    async login(email: string, password: string) {
      const result = await request<AuthResponse>("/auth/login", {
        method: "POST",
        json: { email, password },
      });
      this.user = result.user;
    },
    async bootstrap(householdName: string, email: string, password: string) {
      const result = await request<AuthResponse>("/auth/bootstrap", {
        method: "POST",
        json: { household_name: householdName, email, password },
      });
      this.user = result.user;
    },
    async logout() {
      await request<void>("/auth/logout", { method: "POST" });
      this.user = null;
    },
    async logoutAll() {
      await request<void>("/auth/logout-all", { method: "POST" });
      this.user = null;
    },
  },
});
