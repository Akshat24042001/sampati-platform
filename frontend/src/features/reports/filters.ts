/** The Reports filter: a range of local days, one zone or all, one priority or all. Kept in the URL. */

export const PRIORITIES = ["all", "high", "medium", "low"] as const;
export type Priority = (typeof PRIORITIES)[number];

export const PRESETS = ["today", "yesterday", "last7", "last30", "thisMonth", "custom"] as const;
export type PresetId = (typeof PRESETS)[number];
export const DEFAULT_PRESET: Exclude<PresetId, "custom"> = "last7";

export interface ReportFilter {
  /** Local days as YYYY-MM-DD, both included. */
  from: string;
  to: string;
  zone: string | null;
  priority: Priority;
}

const WEEK_DAYS = 7;
const MONTH_DAYS = 30;
const MS_PER_DAY = 86_400_000;
const ISO_DAY = /^(\d{4})-(\d{2})-(\d{2})$/;
const PAD = 2;
const ISO_DAY_LENGTH = 10;

const pad = (n: number): string => String(n).padStart(PAD, "0");

/** The browser's local calendar day of `d`. */
export function isoDay(d: Date): string {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

/** Milliseconds at UTC midnight of a YYYY-MM-DD day, or null when it is not a real day. */
function dayMs(iso: string): number | null {
  const m = ISO_DAY.exec(iso);
  if (!m) return null;
  const ms = Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  return new Date(ms).toISOString().slice(0, ISO_DAY_LENGTH) === iso ? ms : null;
}

export const isDay = (iso: string): boolean => dayMs(iso) !== null;

export function addDays(iso: string, n: number): string {
  const ms = dayMs(iso);
  if (ms === null) return iso;
  return new Date(ms + n * MS_PER_DAY).toISOString().slice(0, ISO_DAY_LENGTH);
}

/** Days from `from` to `to`, both included. */
export function dayCount(from: string, to: string): number {
  const a = dayMs(from);
  const b = dayMs(to);
  return a === null || b === null ? 0 : Math.round((b - a) / MS_PER_DAY) + 1;
}

export function presetRange(id: Exclude<PresetId, "custom">, today: Date): { from: string; to: string } {
  const day = isoDay(today);
  switch (id) {
    case "today":
      return { from: day, to: day };
    case "yesterday":
      return { from: addDays(day, -1), to: addDays(day, -1) };
    case "last7":
      return { from: addDays(day, 1 - WEEK_DAYS), to: day };
    case "last30":
      return { from: addDays(day, 1 - MONTH_DAYS), to: day };
    case "thisMonth":
      return { from: `${day.slice(0, "YYYY-MM-".length)}01`, to: day };
  }
}

/** Which preset the range matches, or custom. */
export function matchPreset(from: string, to: string, today: Date): PresetId {
  for (const id of PRESETS) {
    if (id === "custom") continue;
    const r = presetRange(id, today);
    if (r.from === from && r.to === to) return id;
  }
  return "custom";
}

export function defaultFilter(today: Date): ReportFilter {
  return { ...presetRange(DEFAULT_PRESET, today), zone: null, priority: "all" };
}

/** Read the filter from a URL query (?from=&to=&zone=&p=). Anything missing or wrong falls back to the default. */
export function parseFilter(search: string, today: Date): ReportFilter {
  const q = new URLSearchParams(search);
  const base = defaultFilter(today);
  const from = q.get("from") ?? "";
  const to = q.get("to") ?? "";
  const range = isDay(from) && isDay(to) && from <= to ? { from, to } : { from: base.from, to: base.to };
  const p = q.get("p") ?? "";
  const priority = (PRIORITIES as readonly string[]).includes(p) ? (p as Priority) : "all";
  const zone = q.get("zone") || null;
  return { ...range, zone, priority };
}

/** The URL query for a filter, so a shared link opens the same view. */
export function serialiseFilter(f: ReportFilter): string {
  const q = new URLSearchParams({ from: f.from, to: f.to });
  if (f.zone) q.set("zone", f.zone);
  if (f.priority !== "all") q.set("p", f.priority);
  return `?${q.toString()}`;
}

/** The query for GET /insights. */
export function apiQuery(f: ReportFilter): string {
  const q = new URLSearchParams({ from: f.from, to: f.to });
  if (f.zone) q.set("zone_key", f.zone);
  if (f.priority !== "all") q.set("severity", f.priority);
  return q.toString();
}
