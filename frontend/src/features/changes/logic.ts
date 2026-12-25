/** Turn audit entries into plain words, and keep anything secret off the screen. */

import type { components } from "@/lib/api-types";
import en from "@/lang/en.json";
import { t, type TextKey } from "@/lib/i18n";
import { addDays, presetRange } from "@/features/reports/filters";

export type Entry = components["schemas"]["AuditEntryOut"];

/** The kinds of thing that can be picked in the "type" filter. */
export const TYPES = [
  "rule", "zone", "camera", "config_version", "setting", "user", "session", "incident", "alert_job",
  "permit", "ppe_item", "ppe_test", "training_collection", "training_sample", "training_check",
] as const;

export interface ChangeFilter {
  /** Local days as YYYY-MM-DD, both included. */
  from: string;
  to: string;
  person: string;
  type: string;
}

export const defaultFilter = (today: Date): ChangeFilter => ({ ...presetRange("last30", today), person: "", type: "" });

export const PAGE_SIZE = 25;

/** The query for GET /logs/audit. Days are turned into the browser's local midnights. */
export function apiQuery(f: ChangeFilter, page: number): string {
  const q = new URLSearchParams({
    page: String(page),
    page_size: String(PAGE_SIZE),
    date_from: new Date(`${f.from}T00:00:00`).toISOString(),
    date_to: new Date(`${addDays(f.to, 1)}T00:00:00`).toISOString(),
  });
  if (f.person) q.set("actor_user_id", f.person);
  if (f.type) q.set("entity_type", f.type);
  return q.toString();
}

const ACTIONS: Record<string, Record<string, string>> = en.changes.action;

function didWhat(action: string): string {
  const [group = "", verb = ""] = action.split(".");
  return ACTIONS[group]?.[verb] ?? `${t("changes.didOther")} ${action.replace(/[._]/g, " ")}`;
}

function nameOf(entry: Entry): string | null {
  for (const values of [entry.new_value, entry.old_value]) {
    const name = values?.name ?? values?.username;
    if (typeof name === "string" && name) return name;
  }
  return entry.entity_type === "setting" ? entry.entity_id : null;
}

export function who(entry: Entry): string {
  return entry.actor_label.startsWith("system:") ? t("changes.system") : entry.actor_label;
}

/** For example: asha changed rule 'Working needs at least 2 people'. */
export function sentence(entry: Entry): string {
  const name = nameOf(entry);
  return `${who(entry)} ${didWhat(entry.action)}${name ? ` '${name}'` : ""}`;
}

export const typeLabel = (type: string): string => t(`changes.type.${type}` as TextKey);

const SECRET_KEY = /pass|secret|token|url|credential|hash|authorization|api_?key|idempotency/i;
/** Internal ids mean nothing to a reader. */
const ID_KEY = /(^|_)ids?$/i;
/** Any address with a login in it, and any camera stream address. */
const SECRET_TEXT = /rtsps?:\/\/|:\/\/[^/\s]*@/i;

type Flat = Map<string, string>;

const isRecord = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);

function text(value: unknown): string {
  if (value === null || value === undefined || value === "") return t("changes.none");
  if (typeof value === "boolean") return t(value ? "changes.yes" : "changes.no");
  const out = String(value);
  return SECRET_TEXT.test(out) ? t("changes.hidden") : out;
}

function listText(key: string, list: unknown[]): string {
  if (list.length === 0) return t("changes.none");
  if (key === "polygon") return `${list.length} ${t("changes.points")}`;
  return list
    .map((item) => (isRecord(item) ? [...flatten(item)].map(([k, v]) => `${k}: ${v}`).join(", ") : text(item)))
    .join("; ");
}

/** Nested values become one line each, for example "condition type". Secrets and ids are left out. */
function flatten(values: Record<string, unknown>, prefix = "", out: Flat = new Map()): Flat {
  for (const [key, value] of Object.entries(values)) {
    if (SECRET_KEY.test(key) || ID_KEY.test(key)) continue;
    const label = `${prefix}${key.replace(/_/g, " ")}`;
    if (isRecord(value)) flatten(value, `${label} `, out);
    else out.set(label, Array.isArray(value) ? listText(key, value) : text(value));
  }
  return out;
}

export interface Difference {
  key: string;
  /** null when the entry has only one side. */
  before: string | null;
  after: string;
}

/** With both sides only what changed is listed; with one side, everything on it. */
export function differences(entry: Entry): Difference[] {
  const old = entry.old_value ? flatten(entry.old_value) : null;
  const next = entry.new_value ? flatten(entry.new_value) : null;
  if (old && next) {
    const none = t("changes.none");
    return [...new Set([...old.keys(), ...next.keys()])]
      .map((key) => ({ key, before: old.get(key) ?? none, after: next.get(key) ?? none }))
      .filter((d) => d.before !== d.after);
  }
  return [...(next ?? old ?? new Map<string, string>())].map(([key, after]) => ({ key, before: null, after }));
}
