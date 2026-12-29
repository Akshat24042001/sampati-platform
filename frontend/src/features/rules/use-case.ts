import type { components } from "@/lib/api-types";
import { alwaysOn } from "./window";
import { PPE_MEASURE, type Compare, type RuleForm, type Severity, type ZoneMeasure } from "./sentence";

export type RuleChoices = components["schemas"]["RuleChoicesOut"];
export type UseCase = components["schemas"]["ClientUseCase"];

const SECONDS_PER_MINUTE = 60;

/** Any rule can be made: a site that is not sold by use case, or an answer still on its way. */
export const ANY_RULE: RuleChoices = { only_these: false, use_cases: [] };

export function lasting(seconds: number): Pick<RuleForm, "duration" | "unit"> {
  const minutes = seconds % SECONDS_PER_MINUTE === 0 && seconds > 0;
  return { duration: String(minutes ? seconds / SECONDS_PER_MINUTE : seconds), unit: minutes ? "min" : "s" };
}

const nameFor = (use: UseCase, zoneName: string): string => (zoneName ? `${use.name}: ${zoneName}` : use.name);

/** Another zone: a name made by the use case follows it, a name the person typed stays. */
export function changeZone(form: RuleForm, zoneId: string, zones: { id: string; name: string }[], choices: RuleChoices): Partial<RuleForm> {
  const nameOf = (id: string): string => zones.find((z) => z.id === id)?.name ?? "";
  const use = choices.use_cases.find((u) => u.id === form.useCase);
  return use && form.name === nameFor(use, nameOf(form.zoneId)) ? { zoneId, name: nameFor(use, nameOf(zoneId)) } : { zoneId };
}

/** Picking a use case fills the whole rule. The zone stays as picked. */
export function applyUseCase(form: RuleForm, use: UseCase, zoneName: string): RuleForm {
  return {
    ...form,
    ...lasting(use.for_seconds),
    useCase: use.id,
    name: nameFor(use, zoneName),
    measure: use.measure as ZoneMeasure,
    compare: use.compare as Compare,
    value: String(use.value),
    severity: use.severity as Severity,
    window: use.window ? { on: true, days: [...use.window.days], start: use.window.start, end: use.window.end } : alwaysOn(),
    permit: use.permit,
  };
}

/** What may still be changed: `meaning` is what is watched and which way, `value` is the number. */
export interface Locks {
  meaning: boolean;
  value: boolean;
}

/** The server refuses the same changes; this only keeps them off the screen. */
export function locksOf(form: RuleForm, saved: RuleForm | null, choices: RuleChoices): Locks {
  if (form.useCase !== null) {
    const use = choices.use_cases.find((u) => u.id === form.useCase);
    return { meaning: true, value: !use?.value_open };
  }
  if (!choices.only_these) return { meaning: false, value: false };
  return { meaning: true, value: form.measure === PPE_MEASURE || Number(saved?.value ?? form.value) <= 1 };
}

/** A client on a site with use cases has to pick one before anything else is asked. */
export const mustPick = (form: RuleForm, choices: RuleChoices): boolean =>
  choices.only_these && form.id === null && form.useCase === null;
