import type { Setting } from "@/features/settings/logic";

/**
 * A rule's optional alert limits (D45) and its own "how still counts" (D46), kept as text while typing.
 * An empty box means the site setting (or no cap for "at most").
 */

export type StillPreset = "default" | "strict" | "normal" | "loose" | "custom";
export const STILL_PRESETS: StillPreset[] = ["default", "strict", "normal", "loose", "custom"];

/**
 * The one place the presets are defined (DECISIONS D46). Strict: must stay still longer and move less,
 * so fewer alerts. Normal is the same as the camera defaults. Loose counts sooner, with bigger moves.
 */
export const STILL_VALUES: Record<"strict" | "normal" | "loose", { window_seconds: number; move_limit: number }> = {
  strict: { window_seconds: 10, move_limit: 0.03 },
  normal: { window_seconds: 4, move_limit: 0.05 },
  loose: { window_seconds: 3, move_limit: 0.08 },
};

/** Same limits as the settings `still.window_seconds` and `still.move_limit`. */
const STILL_WINDOW = { min: 2, max: 600 };
const STILL_LIMIT = { min: 0.01, max: 0.3 };
const MAX_COOLDOWN_MINUTES = 1440;
const MAX_CLEAR_AFTER_SECONDS = 3600;
const MAX_PER_HOUR = 3600;
const SECONDS_PER_MINUTE = 60;

/** Registry defaults, shown until the settings have loaded (docs/SETTINGS.md section 6). */
const FALLBACK = { cooldownMinutes: 30, clearAfterSeconds: 60 };
const COOLDOWN_KEY = "rules.cooldown_minutes";
const CLEAR_AFTER_KEY = "rules.clear_after_seconds";

export interface StillForm {
  preset: StillPreset;
  window: string;
  limit: string;
}

export interface LimitsForm {
  /** Minutes; empty means the site setting. */
  cooldown: string;
  /** Seconds; empty means the site setting. */
  clearAfter: string;
  /** Empty means no cap. */
  maxPerHour: string;
  still: StillForm;
}

export interface LimitDefaults {
  cooldownMinutes: number;
  clearAfterSeconds: number;
}

export const emptyLimits = (): LimitsForm => ({
  cooldown: "",
  clearAfter: "",
  maxPerHour: "",
  still: { preset: "default", window: "", limit: "" },
});

/** The site values a rule falls back to, from the settings list when it is there. */
export function limitDefaults(settings: Setting[] | undefined): LimitDefaults {
  const value = (key: string, fallback: number): number => {
    const v = settings?.find((s) => s.key === key)?.value;
    return typeof v === "number" ? v : fallback;
  };
  return {
    cooldownMinutes: value(COOLDOWN_KEY, FALLBACK.cooldownMinutes),
    clearAfterSeconds: value(CLEAR_AFTER_KEY, FALLBACK.clearAfterSeconds),
  };
}

function presetOf(still: { window_seconds: number; move_limit: number }): StillPreset {
  const found = (Object.keys(STILL_VALUES) as (keyof typeof STILL_VALUES)[]).find(
    (k) => STILL_VALUES[k].window_seconds === still.window_seconds && STILL_VALUES[k].move_limit === still.move_limit,
  );
  return found ?? "custom";
}

interface RuleLimits {
  cooldown_seconds?: number | null;
  clear_after_seconds?: number | null;
  max_per_hour?: number | null;
  still?: { window_seconds: number; move_limit: number } | null;
}

const text = (n: number | null | undefined): string => (n === null || n === undefined ? "" : String(n));

export function limitsOf(rule: RuleLimits): LimitsForm {
  const cooldown = rule.cooldown_seconds;
  const still = rule.still;
  return {
    cooldown: cooldown === null || cooldown === undefined ? "" : String(cooldown / SECONDS_PER_MINUTE),
    clearAfter: text(rule.clear_after_seconds),
    maxPerHour: text(rule.max_per_hour),
    still: still ? { preset: presetOf(still), window: String(still.window_seconds), limit: String(still.move_limit) } : emptyLimits().still,
  };
}

const num = (value: string): number | null => {
  const n = Number(value.trim());
  return value.trim() === "" || !Number.isFinite(n) ? null : n;
};

const numberIn = (value: string, min: number, max: number, whole = true): boolean => {
  if (value.trim() === "") return true;
  const n = num(value);
  return n !== null && (!whole || Number.isInteger(n)) && n >= min && n <= max;
};

/** "limits" or "still" when a box holds a value that cannot be saved, else null. */
export function limitsProblem(f: LimitsForm, isStill: boolean): "limits" | "still" | null {
  const ok =
    numberIn(f.cooldown, 0, MAX_COOLDOWN_MINUTES, false) &&
    numberIn(f.clearAfter, 0, MAX_CLEAR_AFTER_SECONDS) &&
    numberIn(f.maxPerHour, 1, MAX_PER_HOUR);
  if (!ok) return "limits";
  if (!isStill || f.still.preset !== "custom") return null;
  const w = num(f.still.window);
  const l = num(f.still.limit);
  const good = w !== null && l !== null && w >= STILL_WINDOW.min && w <= STILL_WINDOW.max && l >= STILL_LIMIT.min && l <= STILL_LIMIT.max;
  return good ? null : "still";
}

/** The API fields. Empty boxes are sent as null so the setting applies. */
export function limitsBody(f: LimitsForm, isStill: boolean): { [K in keyof RuleLimits]-?: Exclude<RuleLimits[K], undefined> } {
  const minutes = num(f.cooldown);
  const preset = f.still.preset;
  let still: { window_seconds: number; move_limit: number } | null = null;
  if (isStill) {
    if (preset === "custom") still = { window_seconds: num(f.still.window) ?? 0, move_limit: num(f.still.limit) ?? 0 };
    else if (preset !== "default") still = STILL_VALUES[preset];
  }
  return {
    cooldown_seconds: minutes === null ? null : Math.round(minutes * SECONDS_PER_MINUTE),
    clear_after_seconds: num(f.clearAfter),
    max_per_hour: num(f.maxPerHour),
    still,
  };
}
