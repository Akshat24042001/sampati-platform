import type { components } from "@/lib/api-types";
import { t, tf, type TextKey } from "@/lib/i18n";

export type Rule = components["schemas"]["RuleOut"];
export type RulesReply = components["schemas"]["RulesOut"];
export type RuleBody = components["schemas"]["RuleIn"];
export type Compare = RuleBody["compare"];
export type Severity = RuleBody["severity"];

export const ZONE_MEASURE = "people_in_zone";
export const STILL_MEASURE = "people_still_in_zone";
/** People without safety kit items, Preview (D38). */
export const PPE_MEASURE = "people_missing_ppe";
export const MEASURES = [ZONE_MEASURE, STILL_MEASURE, PPE_MEASURE] as const;
export type ZoneMeasure = (typeof MEASURES)[number];
export type Unit = "s" | "min";
export const UNITS: Unit[] = ["s", "min"];
export const COMPARES: Compare[] = ["lt", "gt", "eq", "lte", "gte"];
export const SEVERITIES: Severity[] = ["low", "medium", "high"];
const SECONDS_PER_MINUTE = 60;
const MAX_PEOPLE = 200;
const MAX_SECONDS = 86_400;
const TENTHS = 10;
export const DEFAULT_COOLDOWN_SECONDS = 600;

/** The sentence being built. Numbers stay text until saved, so typing is never blocked. */
export interface RuleForm {
  id: string | null;
  name: string;
  zoneId: string;
  measure: ZoneMeasure;
  compare: Compare;
  value: string;
  /** How long the condition must last, in `unit`. */
  duration: string;
  unit: Unit;
  severity: Severity;
  /** Quiet time after an alert, in seconds. Kept as it was when a rule is changed. */
  cooldown: number;
  /** Safety kit item ids, used only by the safety kit measure. */
  items: string[];
}

export type TemplateId = "restricted" | "staffed" | "crowded" | "still" | "ppe";

const PEOPLE = { measure: ZONE_MEASURE, unit: "min" } as const;
export const TEMPLATES: Record<TemplateId, Omit<RuleForm, "id" | "zoneId" | "name" | "cooldown" | "items">> = {
  restricted: { ...PEOPLE, compare: "gt", value: "0", duration: "0", severity: "high" },
  staffed: { ...PEOPLE, compare: "lt", value: "1", duration: "3", severity: "high" },
  crowded: { ...PEOPLE, compare: "gt", value: "5", duration: "1", severity: "medium" },
  still: { measure: STILL_MEASURE, unit: "s", compare: "gt", value: "0", duration: "30", severity: "medium" },
  ppe: { measure: PPE_MEASURE, unit: "s", compare: "gt", value: "0", duration: "10", severity: "high" },
};

const isZoneMeasure = (m: string): m is ZoneMeasure => (MEASURES as readonly string[]).includes(m);

export const emptyForm = (zoneId = ""): RuleForm => ({ id: null, name: "", zoneId, cooldown: DEFAULT_COOLDOWN_SECONDS, items: [], ...TEMPLATES.staffed });

/** A template fills the sentence. The zone stays as picked; the name says what the rule is for. */
export function applyTemplate(form: RuleForm, id: TemplateId, zoneName: string): RuleForm {
  const name = zoneName ? tf(`rules.templateName.${id}`, { zone: zoneName }) : t(`rules.template.${id}`);
  return { ...form, ...TEMPLATES[id], name };
}

export function formOf(rule: Rule): RuleForm {
  const inMinutes = rule.for_seconds % SECONDS_PER_MINUTE === 0;
  return {
    id: rule.rule_key,
    name: rule.name,
    zoneId: rule.zone_ids[0] ?? "",
    measure: isZoneMeasure(rule.measure) ? rule.measure : ZONE_MEASURE,
    compare: rule.compare as Compare,
    value: String(rule.value),
    duration: String(inMinutes ? rule.for_seconds / SECONDS_PER_MINUTE : rule.for_seconds),
    unit: inMinutes ? "min" : "s",
    severity: rule.severity as Severity,
    cooldown: rule.cooldown_seconds ?? DEFAULT_COOLDOWN_SECONDS,
    items: rule.items ?? [],
  };
}

const num = (text: string): number | null => {
  const n = Number(text.trim());
  return text.trim() === "" || !Number.isFinite(n) ? null : n;
};

/** The first thing that stops the rule from being saved, or null when it can be saved. */
export function problem(form: RuleForm): TextKey | null {
  if (form.zoneId === "") return "rules.needZone";
  if (form.measure === PPE_MEASURE && form.items.length === 0) return "rules.needItems";
  const value = num(form.value);
  if (value === null || value < 0 || value > MAX_PEOPLE || !Number.isInteger(value)) return "rules.badValue";
  const seconds = secondsOf(form);
  if (seconds === null || seconds < 0 || seconds > MAX_SECONDS) return "rules.badMinutes";
  return null;
}

/** The duration in whole seconds, or null when it is not a number. */
export function secondsOf(form: RuleForm): number | null {
  const n = num(form.duration);
  return n === null ? null : Math.round(form.unit === "min" ? n * SECONDS_PER_MINUTE : n);
}

/** "at once", "for 30 s", "for 3 min" or "for 1.5 min". */
export function durationText(seconds: number): string {
  if (seconds === 0) return t("rules.atOnce");
  const minutes = seconds / SECONDS_PER_MINUTE;
  if (seconds >= SECONDS_PER_MINUTE && Number.isInteger(minutes * TENTHS)) return tf("rules.forMinutes", { n: minutes });
  return tf("rules.forSeconds", { n: seconds });
}

export function bodyOf(form: RuleForm, zoneName: string): RuleBody {
  const name = form.name.trim() || sentence(form, zoneName);
  return {
    name,
    measure: form.measure,
    zone_ids: [form.zoneId],
    camera_ids: [],
    compare: form.compare,
    value: num(form.value) ?? 0,
    for_seconds: secondsOf(form) ?? 0,
    severity: form.severity,
    cooldown_seconds: form.cooldown,
    items: form.measure === PPE_MEASURE ? form.items : [],
  };
}

/** The rule as one plain sentence, for the list. */
export function sentence(form: RuleForm, zoneName: string): string {
  const time = durationText(secondsOf(form) ?? 0);
  return tf("rules.sentence", {
    measure: t(`rules.measure.${form.measure}`),
    zone: zoneName || t("rules.someZone"),
    compare: t(`rules.compare.${form.compare}`),
    value: form.value,
    time,
    severity: t(`rules.severity.${form.severity}`),
  });
}
