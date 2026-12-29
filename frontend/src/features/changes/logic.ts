/** Turn audit entries into plain words, and keep anything secret off the screen. */

import type { components } from "@/lib/api-types";
import { DAY_TIME, formatWhen, known, LANGUAGES, serverText, t, type TextKey } from "@/lib/i18n";
import { itemName } from "@/features/ppe/names";
import { choiceLabel } from "@/features/settings/logic";
import { addDays, presetRange } from "@/features/reports/filters";

export type Entry = components["schemas"]["AuditEntryOut"];

/** The kinds of thing that can be picked in the "type" filter. */
export const TYPES = [
  "rule", "zone", "camera", "config_version", "setting", "user", "session", "incident", "alert_job",
  "alert_app", "catchup_job", "permit", "ppe_item", "ppe_test", "training_collection", "training_sample", "training_check",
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

function didWhat(action: string): string {
  const [group = "", verb = ""] = action.split(".");
  return known(`changes.action.${group}.${verb}`) ?? `${t("changes.didOther")} ${action.replace(/[._]/g, " ")}`;
}

/** Setting names by key, from the server in the screen language. */
export type SettingNames = ReadonlyMap<string, string>;
const NO_NAMES: SettingNames = new Map();

function nameOf(entry: Entry, settings: SettingNames): string | null {
  for (const values of [entry.new_value, entry.old_value]) {
    const name = values?.name ?? values?.username;
    if (typeof name === "string" && name) return entry.entity_type === "ppe_item" ? itemName(name) : name;
  }
  return entry.entity_type === "setting" ? (settings.get(entry.entity_id ?? "") ?? entry.entity_id) : null;
}

/** A person by username, and Sampati itself by its name in the screen language. */
export const actorName = (label: string): string => (label.startsWith("system:") ? t("changes.system") : label);

/** For example: asha changed rule 'Working needs at least 2 people'. */
export function sentence(entry: Entry, settings: SettingNames = NO_NAMES): string {
  const name = nameOf(entry, settings);
  return `${actorName(entry.actor_label)} ${didWhat(entry.action)}${name ? ` '${name}'` : ""}`;
}

export const typeLabel = (type: string): string => t(`changes.type.${type}` as TextKey);

const SECRET_KEY = /pass|secret|token|url|credential|hash|authorization|api_?key|idempotency/i;
/** Internal ids mean nothing to a reader. */
const ID_KEY = /(^|_)(ids?|key)$|^(snapshot|strip|actions)$/i;
/** Any address with a login in it, and any camera stream address. */
const SECRET_TEXT = /rtsps?:\/\/|:\/\/[^/\s]*@/i;

type Flat = Map<string, string>;

const isRecord = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);

const STAMP = /^\d{4}-\d\d-\d\dT\d\d:\d\d/;
const fieldName = (key: string): string => known(`changes.fields.${key}`) ?? key.replace(/_/g, " ");
/** A fixed word the server stores, in the screen language. Null for anything a person typed. */
export const storedWord = (value: string): string | null => known(`changes.values.${value}`);
/** Fields people type into. Their text is never translated, even when it matches a stored word. */
const TYPED = new Set(["name", "username", "note", "close_note", "work", "words"]);

function text(key: string, value: unknown): string {
  if (value === null || value === undefined || value === "") return t("changes.none");
  if (typeof value === "boolean") return t(value ? "changes.yes" : "changes.no");
  const out = String(value);
  if (SECRET_TEXT.test(out)) return t("changes.hidden");
  if (typeof value !== "string" || TYPED.has(key)) return out;
  if (STAMP.test(out)) return formatWhen(new Date(out), DAY_TIME);
  return storedWord(out) ?? serverText(out);
}

function listText(key: string, list: unknown[]): string {
  if (list.length === 0) return t("changes.none");
  if (key === "polygon") return `${list.length} ${t("changes.points")}`;
  if (key === "days") return list.map((day) => known(`rules.window.day.${String(day)}`) ?? String(day)).join(", ");
  return list
    .map((item) => (isRecord(item) ? [...flatten(item)].map(([k, v]) => `${k}: ${v}`).join(", ") : text(key, item)))
    .join("; ");
}

/** Nested values become one line each, for example "condition type". Secrets and ids are left out. */
function flatten(values: Record<string, unknown>, prefix = "", out: Flat = new Map()): Flat {
  for (const [key, value] of Object.entries(values)) {
    if (SECRET_KEY.test(key) || ID_KEY.test(key)) continue;
    const label = `${prefix}${fieldName(key)}`;
    if (isRecord(value)) flatten(value, `${label} `, out);
    else out.set(label, Array.isArray(value) ? listText(key, value) : text(key, value));
  }
  return out;
}

export interface Difference {
  /** The field, in the screen language. */
  key: string;
  /** null when the entry has only one side. */
  before: string | null;
  after: string;
}

/** A setting's own choice, like a language or a camera stream, is worded as on the Settings screen. */
function wordedValue(entry: Entry, values: Record<string, unknown> | null): Record<string, unknown> | null {
  const value = values?.value;
  if (entry.entity_type !== "setting" || typeof value !== "string") return values;
  const language = LANGUAGES.find((l) => l.code === value)?.name;
  return { ...values, value: language ?? choiceLabel(entry.entity_id ?? "", value) };
}

/** With both sides only what changed is listed; with one side, everything on it. */
export function differences(entry: Entry): Difference[] {
  const [before, after] = [wordedValue(entry, entry.old_value), wordedValue(entry, entry.new_value)];
  const old = before ? flatten(before) : null;
  const next = after ? flatten(after) : null;
  if (old && next) {
    const none = t("changes.none");
    return [...new Set([...old.keys(), ...next.keys()])]
      .map((key) => ({ key, before: old.get(key) ?? none, after: next.get(key) ?? none }))
      .filter((d) => d.before !== d.after);
  }
  return [...(next ?? old ?? new Map<string, string>())].map(([key, after]) => ({ key, before: null, after }));
}
