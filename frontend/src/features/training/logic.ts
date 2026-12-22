import type { TextKey } from "@/lib/i18n";
import type { Mark, Sample } from "./queries";

export const MARKS: Mark[] = ["yes", "no", "unsure"];
const MARK_KEYS: Record<string, Mark> = { "1": "yes", "2": "no", "3": "unsure" };
const PERCENT = 100;
export const QUICK_MINUTES = [30, 60, 120, 480] as const;
const MS_PER_MINUTE = 60_000;

export type KeyAction = { kind: "mark"; value: Mark } | { kind: "next" } | { kind: "prev" } | { kind: "skip" } | { kind: "item"; step: 1 | -1 };

/** 1, 2, 3 mark the item in focus Yes, No, Can't tell; arrows move; S skips to the next unmarked. */
export function keyAction(key: string): KeyAction | null {
  const mark = MARK_KEYS[key];
  if (mark) return { kind: "mark", value: mark };
  if (key === "ArrowRight") return { kind: "next" };
  if (key === "ArrowLeft") return { kind: "prev" };
  if (key === "ArrowDown") return { kind: "item", step: 1 };
  if (key === "ArrowUp") return { kind: "item", step: -1 };
  return key === "s" || key === "S" ? { kind: "skip" } : null;
}

/** A picture counts as marked once every item in `itemIds` has a mark. */
export function isDone(sample: Sample, itemIds: string[]): boolean {
  return itemIds.length > 0 && itemIds.every((id) => sample.labels[id] !== undefined);
}

export function markedCount(samples: Sample[], itemIds: string[]): number {
  return samples.filter((s) => isDone(s, itemIds)).length;
}

/** The next picture after `from` that is not fully marked, wrapping round; `from` when all are. */
export function nextUnmarked(samples: Sample[], itemIds: string[], from: number): number {
  for (let step = 1; step <= samples.length; step += 1) {
    const at = (from + step) % samples.length;
    if (!isDone(samples[at], itemIds)) return at;
  }
  return from;
}

export function percent(part: number, whole: number): number {
  return whole > 0 ? Math.round((part / whole) * PERCENT) : 0;
}

/** Why a camera collection cannot start yet, or null. Uploads need nothing. */
export function windowProblem(cameraId: string, end: Date | null, now: Date = new Date()): TextKey | null {
  if (cameraId === "") return null;
  if (end === null) return "training.needEnd";
  return end.getTime() > now.getTime() ? null : "training.endInPast";
}

export function endAfter(minutes: number, start: Date = new Date()): Date {
  return new Date(start.getTime() + minutes * MS_PER_MINUTE);
}
