import { create } from "zustand";

export interface AuthUser {
  id: string;
  username: string;
  role: string;
  permissions: string[];
}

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
