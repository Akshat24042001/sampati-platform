import type { components } from "@/lib/api-types";
import { t, tf } from "@/lib/i18n";

export type Permit = components["schemas"]["PermitOut"];
export type PermitIn = components["schemas"]["PermitIn"];

export const QUICK_HOURS = [1, 2, 4, 8] as const;
export type ValidFor = (typeof QUICK_HOURS)[number] | "custom";
export const MAX_WORK = 200;
const MS_PER_MINUTE = 60_000;
const MINUTES_PER_HOUR = 60;
const HOURS_PER_DAY = 24;
const PERCENT = 100;

/** The end time: now plus the hours picked, or the next time the clock shows `until` (today or tomorrow). */
export function validUntil(validFor: ValidFor, until: string, now: Date = new Date()): Date | null {
  if (validFor !== "custom") return new Date(now.getTime() + validFor * MINUTES_PER_HOUR * MS_PER_MINUTE);
  const match = /^(\d{2}):(\d{2})$/.exec(until);
  if (!match) return null;
  const end = new Date(now);
  end.setHours(Number(match[1]), Number(match[2]), 0, 0);
  if (end.getTime() <= now.getTime()) end.setDate(end.getDate() + 1);
  return end;
}

/** "2 h 15 min left", "40 min left" or "Ending now". */
export function timeLeft(permit: Pick<Permit, "valid_until">, now: Date = new Date()): string {
  const minutes = Math.max(0, Math.round((Date.parse(permit.valid_until) - now.getTime()) / MS_PER_MINUTE));
  const hours = Math.floor(minutes / MINUTES_PER_HOUR);
  const rest = minutes % MINUTES_PER_HOUR;
  if (minutes === 0) return t("permits.left.now");
  if (hours === 0) return tf("permits.left.minutes", { m: rest });
  if (hours >= HOURS_PER_DAY || rest === 0) return tf("permits.left.hours", { h: hours });
  return tf("permits.left.both", { h: hours, m: rest });
}

/** How much of the permit time has gone, 0 to 100. */
export function usedPercent(permit: Pick<Permit, "opened_at" | "valid_until">, now: Date = new Date()): number {
  const start = Date.parse(permit.opened_at);
  const span = Date.parse(permit.valid_until) - start;
  if (span <= 0) return PERCENT;
  return Math.min(PERCENT, Math.max(0, ((now.getTime() - start) / span) * PERCENT));
}

export const openPermits = (all: Permit[]): Permit[] => all.filter((p) => p.status === "open");
export const endedPermits = (all: Permit[]): Permit[] => all.filter((p) => p.status !== "open");

/** Zone keys that have an open permit, for the badge on the Zones screen. */
export const zonesWithPermit = (all: Permit[]): Set<string> => new Set(openPermits(all).map((p) => p.zone_key));

/** The first thing that stops the permit from being opened, or null. */
export function openProblem(zoneKey: string, work: string, end: Date | null): "permits.needZone" | "permits.needWork" | "permits.needTime" | null {
  if (zoneKey === "") return "permits.needZone";
  if (work.trim() === "" || work.length > MAX_WORK) return "permits.needWork";
  if (end === null) return "permits.needTime";
  return null;
}
