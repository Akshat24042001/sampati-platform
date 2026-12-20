import { tf } from "@/lib/i18n";
import { stateLabel } from "@/features/today/format";
import type { Incident, ZoneState } from "@/features/today/types";

export const FEED_LIMIT = 50;

export interface FeedLine {
  id: number;
  text: string;
}

const TWO_DIGITS = 2;

function hhmm(date: Date): string {
  return `${String(date.getHours()).padStart(TWO_DIGITS, "0")}:${String(date.getMinutes()).padStart(TWO_DIGITS, "0")}`;
}

/** One line for each zone whose state is new or changed since the last look. */
export function zoneLines(prev: ZoneState[] | undefined, next: ZoneState[], now: Date): string[] {
  const before = new Map((prev ?? []).map((z) => [z.zone_key, z.state]));
  return next
    .filter((z) => before.get(z.zone_key) !== z.state)
    .map((z) => tf("live.feedZone", { time: hhmm(now), name: z.name, state: stateLabel(z.state).toLowerCase() }));
}

/** One line for each incident not seen before. */
export function incidentLines(known: Set<string>, incidents: Incident[], zones: ZoneState[]): string[] {
  const names = new Map(zones.map((z) => [z.zone_key, z.name]));
  return incidents
    .filter((i) => !known.has(i.id))
    .map((i) =>
      tf("live.feedIncident", { time: hhmm(new Date(i.opened_at)), name: names.get(i.subject_id) ?? "" }).replace(": .", "."),
    );
}

/** New lines go on top; only the newest FEED_LIMIT stay. */
export function addLines(lines: FeedLine[], texts: string[], nextId: number): FeedLine[] {
  const added = texts.map((text, i) => ({ id: nextId + i, text })).reverse();
  return [...added, ...lines].slice(0, FEED_LIMIT);
}
