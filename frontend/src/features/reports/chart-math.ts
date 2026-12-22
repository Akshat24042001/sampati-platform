/** Small sums for the hand-drawn charts: axis top and ticks, heat steps, shares and changes. */

const NICE_STEPS = [1, 2, 5, 10] as const;
const BASE = 10;
export const TICK_COUNT = 4;
export const HEAT_STEPS = 5;
const PERCENT = 100;

/** The smallest 1, 2 or 5 times a power of ten that is at least `max`. Never below 1. */
export function niceMax(max: number): number {
  if (!(max > 1)) return 1;
  const power = BASE ** Math.floor(Math.log10(max));
  const step = NICE_STEPS.find((s) => s * power >= max) ?? BASE;
  return step * power;
}

/** Whole-number ticks from 0 to a top at or above `max`, about `count` even steps. The last tick is the axis top. */
export function ticks(max: number, count: number = TICK_COUNT): number[] {
  const step = niceMax(max / count);
  const top = Math.max(step, Math.ceil(max / step) * step);
  const out: number[] = [];
  for (let v = 0; v <= top; v += step) out.push(v);
  return out;
}

/** Heat step 1 (lightest) to 5 (darkest) for a value against the largest value. Null means the camera could not see. */
export function heatLevel(value: number | null, max: number): number | null {
  if (value === null) return null;
  if (!(max > 0)) return 1;
  return Math.min(HEAT_STEPS, Math.floor((value / max) * HEAT_STEPS) + 1);
}

/** A share (0 to 1) as a whole percent, or null. */
export function percent(share: number | null | undefined): number | null {
  return share === null || share === undefined ? null : Math.round(share * PERCENT);
}

/** Part of a whole as a percent number (not rounded), 0 when the whole is 0. */
export function partPercent(part: number, whole: number): number {
  return whole > 0 ? (part / whole) * PERCENT : 0;
}

export type Direction = "up" | "down" | "same";

export function change(current: number, previous: number): { direction: Direction; by: number } {
  const by = Math.abs(current - previous);
  if (current > previous) return { direction: "up", by };
  if (current < previous) return { direction: "down", by };
  return { direction: "same", by: 0 };
}

/** A zero-based hour as "14:00 to 15:00". */
export function hourSpan(hour: number): { from: string; to: string } {
  const two = (h: number): string => `${String(h).padStart(2, "0")}:00`;
  return { from: two(hour), to: two(hour + 1) };
}

/** One decimal, dropping ".0". */
export function oneDecimal(n: number): string {
  return String(Math.round(n * BASE) / BASE);
}
