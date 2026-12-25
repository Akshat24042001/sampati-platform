import type { components } from "@/lib/api-types";
import type { TextKey } from "@/lib/i18n";

export type Person = components["schemas"]["UserRow"];
export type NewPerson = components["schemas"]["UserAdd"];
export type PersonChange = components["schemas"]["UserChange"];
export type Role = NewPerson["role"];

/** Matches the backend rule; the server checks it again. */
export const MIN_PASSWORD = 12;
export const MAX_PASSWORD = 256;
export const MAX_USERNAME = 100;

const OWNER = "Owner";
const ROLES: readonly Role[] = ["Owner", "Admin", "Supervisor", "Viewer"];

export interface Me {
  id: string;
  role: string;
}

export const roleKey = (role: string): TextKey => `users.roles.${role}` as TextKey;
export const roleHelpKey = (role: string): TextKey => `users.roleHelp.${role}` as TextKey;

/** Only an Owner can give the Owner role. */
export const rolesFor = (me: Me): Role[] => ROLES.filter((r) => r !== OWNER || me.role === OWNER);

export interface Locks {
  /** Why nothing about this person can be changed, password included. */
  all: TextKey | null;
  role: TextKey | null;
  off: TextKey | null;
}

/** Why a control is disabled. The server enforces the same rules. */
export function locksFor(person: Person, me: Me, people: Person[]): Locks {
  if (person.role === OWNER && me.role !== OWNER) {
    return { all: "users.onlyOwner", role: "users.onlyOwner", off: "users.onlyOwner" };
  }
  const owners = people.filter((p) => p.role === OWNER && p.is_active);
  const last = owners.length === 1 && owners[0]?.id === person.id;
  const self = person.id === me.id;
  return {
    all: null,
    role: last ? "users.lastOwner" : self ? "users.selfRole" : null,
    off: last ? "users.lastOwner" : self ? "users.selfOff" : null,
  };
}

export function addProblem(username: string, password: string): TextKey | null {
  if (username.trim() === "") return "users.needName";
  if (password.length < MIN_PASSWORD) return "users.needPassword";
  return null;
}
