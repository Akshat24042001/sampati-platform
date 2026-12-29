import type { components } from "@/lib/api-types";
import type { TextKey } from "@/lib/i18n";

export type Person = components["schemas"]["UserRow"];
export type NewPerson = components["schemas"]["UserAdd"];
export type PersonChange = components["schemas"]["UserChange"];
export type Role = NewPerson["role"];
export type AccessChoices = components["schemas"]["AccessChoicesOut"];
export type FeatureChoice = components["schemas"]["FeatureChoice"];

/** Matches the backend rule; the server checks it again. */
export const MIN_PASSWORD = 12;
export const MAX_PASSWORD = 256;
export const MAX_USERNAME = 100;

const OWNER = "Owner";
/** Aivaura's own login. It may do what an Owner may. */
const PROVIDER = "Provider";
const looksAfterOwners = (me: Me): boolean => me.role === OWNER || me.role === PROVIDER;
const ROLES: readonly Role[] = ["Owner", "Admin", "Supervisor", "Viewer"];

export interface Me {
  id: string;
  role: string;
}

export const roleKey = (role: string): TextKey => `users.roles.${role}` as TextKey;
export const roleHelpKey = (role: string): TextKey => `users.roleHelp.${role}` as TextKey;

/** Only an Owner can give the Owner role. */
export const rolesFor = (me: Me): Role[] => ROLES.filter((r) => r !== OWNER || looksAfterOwners(me));

export interface Locks {
  /** Why nothing about this person can be changed, password included. */
  all: TextKey | null;
  role: TextKey | null;
  off: TextKey | null;
}

/** Why a control is disabled. The server enforces the same rules. */
export function locksFor(person: Person, me: Me, people: Person[]): Locks {
  if (person.role === OWNER && !looksAfterOwners(me)) {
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

/** What to send for the features: nothing chosen means no limit, sent as null. */
export const limitsOrNull = (features: Record<string, string>): Record<string, string> | null =>
  Object.keys(features).length === 0 ? null : features;

export const sameSet = (a: string[] | null, b: string[] | null): boolean =>
  a === null || b === null ? a === b : a.length === b.length && a.every((id) => b.includes(id));

export const sameLevels = (a: Record<string, string>, b: Record<string, string>): boolean =>
  Object.keys(a).length === Object.keys(b).length && Object.entries(a).every(([k, v]) => b[k] === v);

export function addProblem(username: string, password: string): TextKey | null {
  if (username.trim() === "") return "users.needName";
  if (password.length < MIN_PASSWORD) return "users.needPassword";
  return null;
}
