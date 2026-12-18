import { create } from "zustand";

import type { components } from "@/lib/api-types";

export type AuthUser = components["schemas"]["UserOut"];

interface AuthState {
  user: AuthUser | null;
  accessToken: string | null;
  setSession: (user: AuthUser, accessToken: string) => void;
  clear: () => void;
}

/** Login state only. Memory only: nothing goes to localStorage or sessionStorage. */
export const useAuth = create<AuthState>((set) => ({
  user: null,
  accessToken: null,
  setSession: (user, accessToken) => set({ user, accessToken }),
  clear: () => set({ user: null, accessToken: null }),
}));
