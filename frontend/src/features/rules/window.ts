import { t, tf, type TextKey } from "@/lib/i18n";

/** Days 0 = Monday to 6 = Sunday, as the API keeps them (D42). */
export const DAYS = [0, 1, 2, 3, 4, 5, 6] as const;
export type Permit = "any" | "without" | "with";
export const PERMITS: Permit[] = ["any", "without", "with"];
export const DEFAULT_START = "22:00";
export const DEFAULT_END = "06:00";

export interface WindowForm {
  /** False means the rule is always on. */
  on: boolean;
  days: number[];
  start: string;
  end: string;
}

export const QUICK_DAYS = {
  everyDay: [0, 1, 2, 3, 4, 5, 6],
  monToSat: [0, 1, 2, 3, 4, 5],
  weekend: [5, 6],
} as const satisfies Record<string, readonly number[]>;
export type QuickDays = keyof typeof QUICK_DAYS;

export const alwaysOn = (): WindowForm => ({ on: false, days: [...QUICK_DAYS.monToSat], start: DEFAULT_START, end: DEFAULT_END });

const CLOCK = /^([01]\d|2[0-3]):[0-5]\d$/;
export const goodClock = (text: string): boolean => CLOCK.test(text);

/** An end at or before the start ends on the next day. */
export const crossesMidnight = (w: Pick<WindowForm, "start" | "end">): boolean => w.end <= w.start;

export const dayName = (day: number): string => t(`rules.window.day.${day}` as TextKey);

export function toggleDay(days: number[], day: number): number[] {
  return (days.includes(day) ? days.filter((d) => d !== day) : [...days, day]).sort((a, b) => a - b);
}

const same = (a: readonly number[], b: readonly number[]): boolean => a.length === b.length && a.every((d, i) => d === b[i]);

/** "Every day", "Weekend", "Mon to Sat" for a run, or "Mon, Wed, Fri". */
export function daysText(days: number[]): string {
  const sorted = [...days].sort((a, b) => a - b);
  if (same(sorted, QUICK_DAYS.everyDay)) return t("rules.window.quick.everyDay");
  if (same(sorted, QUICK_DAYS.weekend)) return t("rules.window.quick.weekend");
  const first = sorted[0];
  const last = sorted[sorted.length - 1];
  const run = first !== undefined && last !== undefined && sorted.length > 2 && last - first === sorted.length - 1;
  if (run) return tf("rules.window.range", { from: dayName(first), to: dayName(last) });
  return sorted.map(dayName).join(", ");
}

/** "Mon to Sat, 22:00 to 06:00 next day". */
export function windowText(w: Pick<WindowForm, "days" | "start" | "end">): string {
  const key = crossesMidnight(w) ? "rules.window.timesNextDay" : "rules.window.times";
  return `${daysText(w.days)}, ${tf(key, { start: w.start, end: w.end })}`;
}

/** The first thing wrong with the window, or null. An off window is always fine. */
export function windowProblem(w: WindowForm): TextKey | null {
  if (!w.on) return null;
  if (w.days.length === 0) return "rules.window.needDays";
  if (!goodClock(w.start) || !goodClock(w.end)) return "rules.window.badTime";
  return null;
}
