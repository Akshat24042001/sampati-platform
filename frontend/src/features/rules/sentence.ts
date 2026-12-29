import type { components } from "@/lib/api-types";
import { t, tf, type TextKey } from "@/lib/i18n";
import { emptyLimits, limitsBody, limitsOf, limitsProblem, type LimitsForm } from "./limits";
import { alwaysOn, windowProblem, windowText, type Permit, type WindowForm } from "./window";

export type Rule = components["schemas"]["RuleOut"];
export type RulesReply = components["schemas"]["RulesOut"];
export type RuleBody = components["schemas"]["RuleIn"];
export type Compare = RuleBody["compare"];
export type Severity = RuleBody["severity"];

export const ZONE_MEASURE = "people_in_zone";
export const STILL_MEASURE = "people_still_in_zone";
/** People without safety kit items, Preview (D38). */
export const PPE_MEASURE = "people_missing_ppe";
/** Vehicles and animals, and people on foot where a vehicle is. */
export const THING_MEASURES = ["vehicles_in_zone", "animals_in_zone", "people_near_vehicle"] as const;
export const MEASURES = [ZONE_MEASURE, STILL_MEASURE, PPE_MEASURE, ...THING_MEASURES] as const;
export type ZoneMeasure = (typeof MEASURES)[number];
export type Unit = "s" | "min";
export const UNITS: Unit[] = ["s", "min"];
export const COMPARES: Compare[] = ["lt", "gt", "eq", "lte", "gte"];
export const SEVERITIES: Severity[] = ["low", "medium", "high"];
const SECONDS_PER_MINUTE = 60;
const MAX_PEOPLE = 200;
const MAX_SECONDS = 86_400;
const TENTHS = 10;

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
  /** Optional alert limits and "how still counts" (D45, D46). Empty boxes use the site settings. */
  limits: LimitsForm;
  /** Safety kit item ids, used only by the safety kit measure. */
  items: string[];
  /** When the rule is on (D42). */
  window: WindowForm;
  /** Permit to work on the zone (D43). */
  permit: Permit;
  /** The sold use case it is made from (D73). */
  useCase: string | null;
}

/** Starting points (D51): a zone is only an area, so what it means comes from these rules. */
export type TemplateId = "restricted" | "staffed" | "keep_clear" | "no_lone" | "crowded" | "still" | "ppe" | "near_vehicle" | "vehicle_waiting" | "animal";

const PEOPLE = { measure: ZONE_MEASURE, unit: "min" } as const;
export const TEMPLATES: Record<TemplateId, Omit<RuleForm, "id" | "zoneId" | "name" | "limits" | "items" | "window" | "permit" | "useCase">> = {
  // Short, so somebody who only runs in and out is not missed (D71).
  restricted: { ...PEOPLE, unit: "s", compare: "gt", value: "0", duration: "1", severity: "high" },
  staffed: { ...PEOPLE, compare: "lt", value: "1", duration: "5", severity: "medium" },
  // "Standing" means present this long; walking through is shorter.
  keep_clear: { ...PEOPLE, compare: "gt", value: "0", duration: "2", severity: "medium" },
  no_lone: { ...PEOPLE, compare: "eq", value: "1", duration: "2", severity: "high" },
  // Left empty so the number is asked for: how many is too many differs per area.
  crowded: { ...PEOPLE, compare: "gt", value: "", duration: "1", severity: "medium" },
  still: { measure: STILL_MEASURE, unit: "s", compare: "gt", value: "0", duration: "30", severity: "medium" },
  ppe: { measure: PPE_MEASURE, unit: "s", compare: "gt", value: "0", duration: "30", severity: "high" },
  near_vehicle: { measure: "people_near_vehicle", unit: "s", compare: "gt", value: "0", duration: "3", severity: "high" },
  // Loading and unloading take a while: only a long stay is worth a message.
  vehicle_waiting: { measure: "vehicles_in_zone", unit: "min", compare: "gt", value: "0", duration: "45", severity: "medium" },
  animal: { measure: "animals_in_zone", unit: "s", compare: "gt", value: "0", duration: "10", severity: "medium" },
};

/**
 * Picking a measure. A safety kit rule has one meaning, anyone missing a ticked item (D38), so it
 * always saves "more than 0" and starts at 30 s.
 */
export function measureChange(form: RuleForm, measure: ZoneMeasure): Partial<RuleForm> {
  if (measure !== PPE_MEASURE || form.measure === PPE_MEASURE) return { measure };
  const { compare, value, duration, unit } = TEMPLATES.ppe;
  return { measure, compare, value, duration, unit };
}

const isZoneMeasure = (m: string): m is ZoneMeasure => (MEASURES as readonly string[]).includes(m);

/** What a blank rule starts as: somebody needed, fewer than 1 for 3 minutes, high. */
const BLANK: (typeof TEMPLATES)[TemplateId] = { ...PEOPLE, compare: "lt", value: "1", duration: "3", severity: "high" };

export const emptyForm = (zoneId = ""): RuleForm => ({ id: null, name: "", zoneId, limits: emptyLimits(), items: [], window: alwaysOn(), permit: "any", useCase: null, ...BLANK });

/** A template fills the sentence. The zone stays as picked; the name says what the rule is for. */
export function applyTemplate(form: RuleForm, id: TemplateId, zoneName: string): RuleForm {
  const name = zoneName ? tf(`rules.templateName.${id}`, { zone: zoneName }) : t(`rules.template.${id}`);
  return { ...form, ...TEMPLATES[id], name, useCase: null };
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
    limits: limitsOf(rule),
    items: rule.items ?? [],
    window: rule.window ? { on: true, days: [...rule.window.days], start: rule.window.start, end: rule.window.end } : alwaysOn(),
    permit: rule.permit ?? "any",
    useCase: rule.use_case_id ?? null,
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
  if (form.compare === "eq" && value < 1) return "rules.eqNeedsOne";
  const seconds = secondsOf(form);
  if (seconds === null || seconds < 0 || seconds > MAX_SECONDS) return "rules.badMinutes";
  const limits = limitsProblem(form.limits, form.measure === STILL_MEASURE);
  if (limits === "limits") return "rules.badLimits";
  if (limits === "still") return "rules.still.bad";
  return windowProblem(form.window);
}

/** The duration in whole seconds, or null when it is not a number. */
export function secondsOf(form: Pick<RuleForm, "duration" | "unit">): number | null {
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

/** "Exactly" is offered only when the number is 1 or more: exactly 0 is the same as "fewer than 1". */
export function comparesFor(value: string): Compare[] {
  const n = num(value);
  return n !== null && n < 1 ? COMPARES.filter((c) => c !== "eq") : COMPARES;
}

export function bodyOf(form: RuleForm, zoneName: string): RuleBody {
  const name = form.name.trim() || sentence(form, zoneName);
  return {
    name,
    measure: form.measure,
    zone_ids: [form.zoneId],
    camera_ids: [],
    compare: form.measure === PPE_MEASURE ? "gt" : form.compare,
    value: form.measure === PPE_MEASURE ? 0 : (num(form.value) ?? 0),
    for_seconds: secondsOf(form) ?? 0,
    severity: form.severity,
    ...limitsBody(form.limits, form.measure === STILL_MEASURE),
    items: form.measure === PPE_MEASURE ? form.items : [],
    window: form.window.on ? { days: form.window.days, start: form.window.start, end: form.window.end } : null,
    permit: form.permit,
    use_case_id: form.useCase,
  };
}

/** The sentence with when it is on and the permit: "..., Mon to Sat, 22:00 to 06:00 next day, only without a permit". */
export function fullSentence(form: RuleForm, zoneName: string): string {
  const parts = [sentence(form, zoneName)];
  if (form.window.on) parts.push(windowText(form.window));
  if (form.permit !== "any") parts.push(t(`rules.permit.short.${form.permit}`));
  return parts.join(", ");
}

/** The rule as one plain sentence, used as the name of an unnamed rule. */
export function sentence(form: RuleForm, zoneName: string): string {
  const time = durationText(secondsOf(form) ?? 0);
  const zone = zoneName || t("rules.someZone");
  if (form.measure === PPE_MEASURE) return tf("rules.ppeSentence", { zone, time, severity: t(`rules.severity.${form.severity}`) });
  return tf("rules.sentence", {
    measure: t(`rules.measure.${form.measure}`),
    zone: zoneName || t("rules.someZone"),
    compare: t(`rules.compare.${form.compare}`),
    value: form.value,
    time,
    severity: t(`rules.severity.${form.severity}`),
  });
}
