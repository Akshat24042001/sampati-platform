import type { components } from "@/lib/api-types";
import { t, tf, type TextKey } from "@/lib/i18n";
import { windowText } from "./window";

export type ItemChange = components["schemas"]["ItemChange"];
export type FieldChange = components["schemas"]["FieldChange"];

const FIELDS = new Set([
  "name", "polygon", "min_people", "max_people", "camera_ids", "measure", "zone_ids",
  "compare", "value", "for_seconds", "severity", "cooldown_seconds", "clear_after_seconds", "max_per_hour", "still", "window", "permit", "enabled",
]);
const HIDDEN = new Set(["camera_ids", "measure", "zone_ids", "use_case_id", "given"]);

export const fieldLabel = (field: string): string =>
  FIELDS.has(field) ? t(`rules.field.${field}` as TextKey) : field;

/** Fields worth showing to a non-technical owner: ids and inner names stay out. */
export const shownFields = (fields: FieldChange[]): FieldChange[] => fields.filter((f) => !HIDDEN.has(f.field));

/** A saved value in plain words: corners are counted, no limit is said, seconds stay seconds. */
export function valueText(field: string, value: unknown): string {
  if ((value === null || value === undefined) && field === "window") return t("rules.window.always");
  if (value === null || value === undefined) return field === "max_people" || field === "max_per_hour" ? t("rules.noLimit") : "-";
  if (typeof value === "boolean") return t(value ? "rules.on" : "rules.off");
  if (Array.isArray(value)) return field === "polygon" ? tf("rules.corners", { n: value.length }) : String(value.length);
  if (field === "compare" && typeof value === "string") return t(`rules.compare.${value}` as TextKey);
  if (field === "severity" && typeof value === "string") return t(`rules.severity.${value}` as TextKey);
  if (field === "window") return isWindow(value) ? windowText(value) : t("rules.window.always");
  if (field === "permit" && typeof value === "string") return t(`rules.permit.option.${value}` as TextKey);
  if (field === "still" && isStill(value)) return `${value.window_seconds} s, ${value.move_limit}`;
  if (typeof value === "object") return "-";
  return String(value);
}

export const changeLabel = (c: ItemChange): string => t(`rules.change.${c.change}`);

function isWindow(value: unknown): value is { days: number[]; start: string; end: string } {
  if (typeof value !== "object" || value === null) return false;
  const v = value as Record<string, unknown>;
  return Array.isArray(v.days) && typeof v.start === "string" && typeof v.end === "string";
}

function isStill(value: unknown): value is { window_seconds: number; move_limit: number } {
  if (typeof value !== "object" || value === null) return false;
  const v = value as Record<string, unknown>;
  return typeof v.window_seconds === "number" && typeof v.move_limit === "number";
}
