import { t, tf } from "@/lib/i18n";
import { clockOn, hasLimits, zoneStateLabel } from "@/features/today/format";
import type { Incident, ZoneState } from "@/features/today/types";
import type { components } from "@/lib/api-types";

export type Rule = components["schemas"]["RuleOut"];

export const FEED_LIMIT = 50;
const PEOPLE_MEASURE = "people_in_zone";
const COUNTING_DOWN = new Set(["short", "empty", "over_limit"]);
const MS_PER_SECOND = 1000;

export interface FeedLine {
  id: number;
  text: string;
  /** When it happened (ms), so lines show in time order, newest on top. */
  at: number;
}

export interface FeedEntry {
  text: string;
  at: number;
}

const TWO_DIGITS = 2;

function hhmm(date: Date): string {
  return `${String(date.getHours()).padStart(TWO_DIGITS, "0")}:${String(date.getMinutes()).padStart(TWO_DIGITS, "0")}`;
}

/** "1 person" or "2 people"; nothing when the count is not known. */
export function peopleText(count: number | null | undefined): string | null {
  if (count === null || count === undefined) return null;
  return count === 1 ? t("live.onePerson") : tf("live.people", { count });
}

/** Seconds the rule waits before it alerts for this zone, or null when no rule watches it or it is fine. */
export function ruleSeconds(rules: Rule[], zone: ZoneState): number | null {
  if (!COUNTING_DOWN.has(zone.state)) return null;
  const rule = rules.find((r) => r.measure === PEOPLE_MEASURE && r.zone_ids.includes(zone.zone_key));
  return rule ? rule.for_seconds : null;
}

/** Seconds left before the alert, counted from when the zone entered its state. Never below 0. */
export function secondsLeft(forSeconds: number, since: string | null, nowMs: number): number {
  const started = since ? new Date(since).getTime() : nowMs;
  return Math.max(0, Math.ceil(forSeconds - (nowMs - started) / MS_PER_SECOND));
}

function what(zone: ZoneState, rules: Rule[]): string {
  // A zone without limits already says its count in the state words.
  const people = zone.state === "empty" || !hasLimits(zone) ? null : peopleText(zone.count);
  const seconds = ruleSeconds(rules, zone);
  const parts = [people, zoneStateLabel(zone).toLowerCase(), seconds === null ? null : tf("live.alertIn", { seconds })];
  return parts.filter((p): p is string => p !== null).join(", ");
}

/** One line for each zone whose state or people count is new or changed since the last look. */
export function zoneLines(prev: ZoneState[] | undefined, next: ZoneState[], rules: Rule[], now: Date): string[] {
  const before = new Map((prev ?? []).map((z) => [z.zone_key, `${z.state}/${z.count ?? ""}`]));
  return next
    .filter((z) => before.get(z.zone_key) !== `${z.state}/${z.count ?? ""}`)
    .map((z) => tf("live.feedZone", { time: hhmm(now), name: z.name, what: what(z, rules) }));
}

/** One entry for each incident not seen before, named after its rule, at the time it opened. */
export function incidentEntries(known: Set<string>, incidents: Incident[], rules: Rule[], zones: ZoneState[]): FeedEntry[] {
  return incidents
    .filter((i) => !known.has(i.id))
    .map((i) => {
      const name =
        rules.find((r) => r.rule_key === i.rule_key)?.name ?? zones.find((z) => z.zone_key === i.subject_id)?.name ?? "";
      const opened = new Date(i.opened_at);
      return { text: tf("live.feedIncident", { time: clockOn(i.opened_at), name }), at: opened.getTime() };
    });
}

/** The text of `incidentEntries`. */
export function incidentLines(known: Set<string>, incidents: Incident[], rules: Rule[], zones: ZoneState[]): string[] {
  return incidentEntries(known, incidents, rules, zones).map((e) => e.text);
}

/** New lines go on top; only the newest FEED_LIMIT stay. */
export function addLines(lines: FeedLine[], entries: FeedEntry[], nextId: number): FeedLine[] {
  const added = entries.map((e, i) => ({ id: nextId + i, text: e.text, at: e.at })).reverse();
  // Sorted by time, newest first; lines with the same time keep their arrival order (newest first).
  return [...added, ...lines].sort((a, b) => b.at - a.at).slice(0, FEED_LIMIT);
}
