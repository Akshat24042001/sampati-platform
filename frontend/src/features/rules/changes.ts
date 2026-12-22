import type { components } from "@/lib/api-types";
import { t, tf, type TextKey } from "@/lib/i18n";

export type ItemChange = components["schemas"]["ItemChange"];
export type FieldChange = components["schemas"]["FieldChange"];

const FIELDS = new Set([
  "name", "polygon", "min_people", "max_people", "camera_ids", "measure", "zone_ids",
  "compare", "value", "for_seconds", "severity", "cooldown_seconds",
]);
const HIDDEN = new Set(["camera_ids", "measure", "zone_ids"]);

export const fieldLabel = (field: string): string =>
  FIELDS.has(field) ? t(`rules.field.${field}` as TextKey) : field;

/** Fields worth showing to a non-technical owner: ids and inner names stay out. */
export const shownFields = (fields: FieldChange[]): FieldChange[] => fields.filter((f) => !HIDDEN.has(f.field));

/** A saved value in plain words: corners are counted, no limit is said, seconds stay seconds. */
export function valueText(field: string, value: unknown): string {
  if (value === null || value === undefined) return field === "max_people" ? t("rules.noLimit") : "-";
  if (Array.isArray(value)) return field === "polygon" ? tf("rules.corners", { n: value.length }) : String(value.length);
  if (field === "compare" && typeof value === "string") return t(`rules.compare.${value}` as TextKey);
  if (field === "severity" && typeof value === "string") return t(`rules.severity.${value}` as TextKey);
  if (typeof value === "object") return "-";
  return String(value);
}

export const changeLabel = (c: ItemChange): string => t(`rules.change.${c.change}`);
