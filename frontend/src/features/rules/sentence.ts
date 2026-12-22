import type { components } from "@/lib/api-types";
import { t, tf, type TextKey } from "@/lib/i18n";

export type Rule = components["schemas"]["RuleOut"];
export type RulesReply = components["schemas"]["RulesOut"];
export type RuleBody = components["schemas"]["RuleIn"];
export type Compare = RuleBody["compare"];
export type Severity = RuleBody["severity"];

export const ZONE_MEASURE = "people_in_zone";
export const COMPARES: Compare[] = ["lt", "gt", "eq", "lte", "gte"];
export const SEVERITIES: Severity[] = ["low", "medium", "high"];
const SECONDS_PER_MINUTE = 60;
const MAX_PEOPLE = 200;
const MAX_MINUTES = 1440;
export const DEFAULT_COOLDOWN_SECONDS = 600;

/** The sentence being built. Numbers stay text until saved, so typing is never blocked. */
export interface RuleForm {
  id: string | null;
  name: string;
  zoneId: string;
  compare: Compare;
  value: string;
  minutes: string;
  severity: Severity;
  /** Quiet time after an alert, in seconds. Kept as it was when a rule is changed. */
  cooldown: number;
}

export type TemplateId = "restricted" | "staffed" | "crowded";

export const TEMPLATES: Record<TemplateId, Omit<RuleForm, "id" | "zoneId" | "name" | "cooldown">> = {
  restricted: { compare: "gt", value: "0", minutes: "0", severity: "high" },
  staffed: { compare: "lt", value: "1", minutes: "3", severity: "high" },
  crowded: { compare: "gt", value: "5", minutes: "1", severity: "medium" },
};

export const emptyForm = (zoneId = ""): RuleForm => ({ id: null, name: "", zoneId, cooldown: DEFAULT_COOLDOWN_SECONDS, ...TEMPLATES.staffed });

/** A template fills the sentence. The zone stays as picked; the name says what the rule is for. */
export function applyTemplate(form: RuleForm, id: TemplateId, zoneName: string): RuleForm {
  const name = zoneName ? tf(`rules.templateName.${id}`, { zone: zoneName }) : t(`rules.template.${id}`);
  return { ...form, ...TEMPLATES[id], name };
}

export function formOf(rule: Rule): RuleForm {
  return {
    id: rule.rule_key,
    name: rule.name,
    zoneId: rule.zone_ids[0] ?? "",
    compare: rule.compare as Compare,
    value: String(rule.value),
    minutes: String(rule.for_seconds / SECONDS_PER_MINUTE),
    severity: rule.severity as Severity,
    cooldown: rule.cooldown_seconds ?? DEFAULT_COOLDOWN_SECONDS,
  };
}

const num = (text: string): number | null => {
  const n = Number(text.trim());
  return text.trim() === "" || !Number.isFinite(n) ? null : n;
};

/** The first thing that stops the rule from being saved, or null when it can be saved. */
export function problem(form: RuleForm): TextKey | null {
  if (form.zoneId === "") return "rules.needZone";
  const value = num(form.value);
  if (value === null || value < 0 || value > MAX_PEOPLE || !Number.isInteger(value)) return "rules.badValue";
  const minutes = num(form.minutes);
  if (minutes === null || minutes < 0 || minutes > MAX_MINUTES) return "rules.badMinutes";
  return null;
}

export function bodyOf(form: RuleForm, zoneName: string): RuleBody {
  const name = form.name.trim() || sentence(form, zoneName);
  return {
    name,
    measure: ZONE_MEASURE,
    zone_ids: [form.zoneId],
    camera_ids: [],
    compare: form.compare,
    value: num(form.value) ?? 0,
    for_seconds: Math.round((num(form.minutes) ?? 0) * SECONDS_PER_MINUTE),
    severity: form.severity,
    cooldown_seconds: form.cooldown,
  };
}

/** The rule as one plain sentence, for the list. */
export function sentence(form: RuleForm, zoneName: string): string {
  const minutes = num(form.minutes) ?? 0;
  const time = minutes === 0 ? t("rules.atOnce") : tf("rules.forMinutes", { n: minutes });
  return tf("rules.sentence", {
    zone: zoneName || t("rules.someZone"),
    compare: t(`rules.compare.${form.compare}`),
    value: form.value,
    time,
    severity: t(`rules.severity.${form.severity}`),
  });
}
