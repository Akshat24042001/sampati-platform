import type { components } from "@/lib/api-types";

export type Setting = components["schemas"]["SettingOut"];
export const SITE_LEVEL = "site";
export const OWNER = "Owner";
export const OWNER_ONLY = "owner";

export interface Group {
  area: string;
  items: Setting[];
}

/** Settings that can be set for the whole site, grouped by the word before the first dot, in order. */
export function groupSettings(all: Setting[]): Group[] {
  const groups = new Map<string, Setting[]>();
  for (const s of all) {
    if (!s.levels.includes(SITE_LEVEL)) continue;
    const area = s.key.split(".")[0] ?? s.key;
    groups.set(area, [...(groups.get(area) ?? []), s]);
  }
  return [...groups].map(([area, items]) => ({ area, items }));
}

/** Changed means a person set it at site level (or a stronger level), not the built-in default. */
export const isChanged = (s: Setting): boolean => s.source !== "default";
export const canReset = (s: Setting): boolean => s.source === SITE_LEVEL;
export const locked = (s: Setting, role: string | undefined): boolean => s.permission === OWNER_ONLY && role !== OWNER;

/** Turn what was typed into the value to send, or null when it is not valid for this setting. */
export function parseValue(s: Setting, text: string): number | string | boolean | null {
  if (s.type === "bool") return text === "true";
  if (s.type === "enum") return s.choices.includes(text) ? text : null;
  if (s.type === "str") return text;
  const n = Number(text);
  if (text.trim() === "" || !Number.isFinite(n)) return null;
  if (s.type === "int" && !Number.isInteger(n)) return null;
  if (s.minimum !== null && n < s.minimum) return null;
  if (s.maximum !== null && n > s.maximum) return null;
  return n;
}

/** A risky value needs a reason before it can be saved or reset. */
export const needsReason = (s: Setting, reason: string): boolean => s.risky && reason.trim() === "";
