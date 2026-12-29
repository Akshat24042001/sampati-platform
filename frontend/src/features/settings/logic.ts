import { known } from "@/lib/i18n";
import type { components } from "@/lib/api-types";

export type Setting = components["schemas"]["SettingOut"];
export const SITE_LEVEL = "site";
export const OWNER = "Owner";
export const PROVIDER = "Provider"; // Aivaura's own login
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
export const locked = (s: Setting, role: string | undefined): boolean => s.permission === OWNER_ONLY && role !== OWNER && role !== PROVIDER;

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

/** Screen sections, in the order they are shown. Each setting area belongs to one. */
export const SECTION_ORDER = ["cameras", "counting", "still", "alerts", "ppe", "privacy", "system"] as const;
export type SectionId = (typeof SECTION_ORDER)[number];
/** The tabs of the Settings screen. General has the language; the rest are the sections. */
export const TABS = ["general", ...SECTION_ORDER] as const;
export type TabId = (typeof TABS)[number];
export const tabOf = (asked: string | null): TabId => TABS.find((tab) => tab === asked) ?? "general";

/** Tabs with something in them for this person. Technical people see every tab. */
export function tabsWith(all: Setting[], technical: boolean): TabId[] {
  if (technical) return [...TABS];
  const used = new Set<TabId>(["general", "alerts", ...sectionGroups(all).map((g) => g.section)]);
  return TABS.filter((tab) => used.has(tab));
}

const SECTION_OF_AREA: Record<string, SectionId> = {
  camera: "cameras",
  health: "cameras",
  buffer: "cameras",
  count: "counting",
  detect: "counting",
  detection: "counting",
  track: "counting",
  zone: "counting",
  still: "still",
  alert: "alerts",
  rules: "alerts",
  incident: "alerts",
  ppe: "ppe",
  access: "privacy",
  privacy: "privacy",
  permits: "alerts",
  live: "system",
};

export const sectionOf = (area: string): SectionId => SECTION_OF_AREA[area] ?? "system";

export interface SectionGroup {
  section: SectionId;
  items: Setting[];
}

/** True when the search text appears in the label or key. An empty search matches everything. */
export function matchesQuery(s: Setting, query: string): boolean {
  const q = query.trim().toLowerCase();
  return q === "" || s.label.toLowerCase().includes(q) || s.key.toLowerCase().includes(q);
}

/** Site-level settings that match the search, put into screen sections. Empty sections are left out. */
export function sectionGroups(all: Setting[], query = ""): SectionGroup[] {
  const found = new Map<SectionId, Setting[]>();
  for (const g of groupSettings(all)) {
    const section = sectionOf(g.area);
    const items = g.items.filter((s) => matchesQuery(s, query));
    if (items.length > 0) found.set(section, [...(found.get(section) ?? []), ...items]);
  }
  return SECTION_ORDER.flatMap((section) => {
    const items = found.get(section);
    return items ? [{ section, items }] : [];
  });
}

/**
 * Expert settings: values that a person on the floor should rarely touch. Decided by key, so a new
 * setting is everyday unless it matches: timeouts, waits and polling, smoothing and hold times, the
 * not-moving window and limit, the person model, hardware and batching, picture quality, tracking
 * (`track.`), the vision poll, and the health sensitivity levels and ratios.
 */
const EXPERT_PATTERN = /(_timeout_seconds|_wait_seconds|_poll_seconds|_level|_ratio)$|^(track|detection|vision)\.|^(count\.(smoothing_seconds|state_hold_seconds)|still\.(window_seconds|move_limit)|detect\.(model|runtime|batch_cameras)|zone\.(feet_dots_kept|body_overlap)|ppe\.max_people_per_check|access\.token_minutes)$/;
export const isExpert = (s: Setting): boolean => EXPERT_PATTERN.test(s.key);

/** A setting key and a choice value as one lookup name, for example `detect_runtime`. */
export const choiceKey = (key: string): string => key.replace(/\./g, "_");

/** The plain words for one choice of an enum setting. Falls back to the code made readable. */
export function choiceLabel(key: string, value: string): string {
  const words = known(`settings.choices.${choiceKey(key)}.${value}`);
  if (words) return words;
  const spaced = value.replace(/_/g, " ");
  return spaced.charAt(0).toUpperCase() + spaced.slice(1);
}
