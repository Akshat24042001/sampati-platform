import { formatWhen, t, tf, type TextKey } from "@/lib/i18n";
import type { Incident, StateName, StatePeriod, ZoneState, ZoneStates } from "./types";

const PERCENT = 100;

/** Clock time as HH:MM in the viewer's time zone. */
export function clock(iso: string): string {
  return formatWhen(new Date(iso), { hour: "2-digit", minute: "2-digit" });
}

export function clockSeconds(ms: number): string {
  return formatWhen(new Date(ms), { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

const MS_PER_SECOND = 1000;
const SECONDS_PER_MINUTE = 60;
const MINUTES_PER_HOUR = 60;

/** How long, in plain words: "45 s", "7 min 15 s", "2 h 5 min". */
export function howLong(ms: number): string {
  const total = Math.max(0, Math.round(ms / MS_PER_SECOND));
  const s = total % SECONDS_PER_MINUTE;
  const allMinutes = Math.floor(total / SECONDS_PER_MINUTE);
  const m = allMinutes % MINUTES_PER_HOUR;
  const h = Math.floor(allMinutes / MINUTES_PER_HOUR);
  if (h > 0) return tf("today.strip.hours", { h, m });
  if (allMinutes > 0) return tf("today.strip.minutes", { m, s });
  return tf("today.strip.seconds", { s });
}

/** Clock time for today, or "20 Dec, 13:35" for any other day. */
export function clockOn(iso: string, now: Date = new Date()): string {
  const d = new Date(iso);
  if (d.toDateString() === now.toDateString()) return clock(iso);
  return `${formatWhen(d, { day: "numeric", month: "short" })}, ${clock(iso)}`;
}

export function stateLabel(state: StateName, restricted = false): string {
  if (restricted && (state === "covered" || state === "over_limit")) {
    return t(state === "covered" ? "today.state.restrictedClear" : "today.state.restrictedInside");
  }
  return t(`today.state.${state}` as TextKey);
}

/** True when a rule gives the zone a people limit. A zone is only an area (D51): without rules it has none. */
export const hasLimits = (zone: Pick<ZoneState, "min_people" | "max_people">): boolean => zone.min_people > 0 || zone.max_people !== null;

/** "1 person", "3 people", or "Watching" when the count is not known. */
export function countText(count: number | null | undefined): string {
  if (count === null || count === undefined) return t("today.state.watching");
  return count === 1 ? t("today.state.onePerson") : tf("today.state.people", { n: count });
}

/** State words for a zone with no limits: only whether anyone was there. Can't see and Off keep theirs. */
export function plainStateLabel(state: StateName): string {
  if (state === "unknown" || state === "off") return stateLabel(state);
  return t(state === "empty" ? "today.state.nobodyThere" : "today.state.peopleThere");
}

/**
 * Zone state in words. A zone with no limits just shows its count, never Staffed or Short.
 * A restricted zone allows nobody: Clear when empty, an alarm when someone is inside.
 * Can't see and Off always keep their own words.
 */
export function zoneStateLabel(zone: Pick<ZoneState, "state" | "min_people" | "max_people"> & { count?: number | null; reconnecting?: boolean }): string {
  if (zone.state === "unknown" && zone.reconnecting) return t("today.state.reconnecting");
  if (!hasLimits(zone) && zone.state !== "unknown" && zone.state !== "off") return countText(zone.count);
  return stateLabel(zone.state, zone.max_people === 0);
}

const MEASURE_TITLES: Record<string, TextKey> = {
  people_in_zone: "today.problems.title.people_in_zone",
  people_still_in_zone: "today.problems.title.people_still_in_zone",
  people_missing_ppe: "today.problems.title.people_missing_ppe",
  camera_health: "today.problems.title.camera_health",
  vehicles_in_zone: "today.problems.title.vehicles_in_zone",
  animals_in_zone: "today.problems.title.animals_in_zone",
  people_near_vehicle: "today.problems.title.people_near_vehicle",
};

const COMPARE_TEXT: Record<string, TextKey> = {
  lt: "today.problems.detail.lt",
  lte: "today.problems.detail.lte",
  gt: "today.problems.detail.gt",
  gte: "today.problems.detail.gte",
  eq: "today.problems.detail.eq",
};

export interface ProblemText {
  title: string;
  detail: string;
  since: string;
}

/** People rules in the same words as the Telegram message: "Someone entered", "Nobody in", "Too many", "Too few". */
function peopleTitle(incident: Incident): TextKey | null {
  if (incident.measure !== "people_in_zone") return null;
  const { compare, threshold } = incident;
  if ((compare === "gt" && threshold === 0) || (compare === "gte" && threshold === 1)) return "today.problems.title.someoneIn";
  if ((compare === "lt" && threshold === 1) || (compare === "lte" && threshold === 0)) return "today.problems.title.nobodyThere";
  if (compare === "gt" || compare === "gte") return "today.problems.title.tooMany";
  if (compare === "lt" || compare === "lte") return "today.problems.title.tooFew";
  if (compare === "eq") return threshold === 1 ? "today.problems.title.onlyOne" : "today.problems.title.exactly";
  return null;
}

function seen(count: number): string {
  if (count <= 0) return t("today.problems.people.none");
  return count === 1 ? t("today.problems.people.one") : tf("today.problems.people.many", { count });
}

/** One plain line: how many were seen and what the rule allows, e.g. "1 person seen inside. Nobody is allowed here." */
function peopleDetail(incident: Incident): string | null {
  const key = peopleTitle(incident);
  if (!key) return null;
  const { compare, threshold, value } = incident;
  const lower = compare === "lt" ? threshold : threshold + 1;
  const upper = compare === "gt" ? threshold : threshold - 1;
  if (key === "today.problems.title.someoneIn") return tf("today.problems.people.someoneIn", { seen: seen(value) });
  if (key === "today.problems.title.nobodyThere") return tf("today.problems.people.nobodyThere", { min: lower });
  if (key === "today.problems.title.onlyOne") return t("today.problems.people.onlyOne");
  if (key === "today.problems.title.exactly") return tf("today.problems.people.exactly", { seen: seen(value) });
  if (key === "today.problems.title.tooMany") return tf("today.problems.people.tooMany", { seen: seen(value), max: upper });
  return tf("today.problems.people.tooFew", { seen: seen(value), min: lower });
}

/** Not moving and safety kit: how many people, e.g. "2 people not moving." */
function measureDetail(incident: Incident): string | null {
  if (incident.measure === "camera_health") return t("today.problems.cameraDetail");
  if (incident.measure === "vehicles_in_zone") return tf("today.problems.vehiclesSeen", { count: incident.value });
  if (incident.measure === "animals_in_zone") return tf("today.problems.animalsSeen", { count: incident.value });
  if (incident.measure === "people_near_vehicle") return tf("today.problems.people.nearVehicle", { seen: seen(incident.value) });
  if (incident.measure === "people_still_in_zone") return tf("today.problems.people.still", { seen: seen(incident.value) });
  if (incident.measure === "people_missing_ppe") return tf("today.problems.people.noKit", { seen: seen(incident.value) });
  return null;
}

/** Plain words for one incident: zone, what was seen against the limit, and since when. */
export function explain(incident: Incident, zones: ZoneState[]): ProblemText {
  // A camera alert is about a camera, not a zone: the reply names it.
  const zone = zones.find((z) => z.zone_key === incident.subject_id)?.name ?? incident.subject_name ?? t("today.problems.unknownZone");
  const titleKey = peopleTitle(incident) ?? MEASURE_TITLES[incident.measure] ?? "today.problems.title.other";
  const detailKey = COMPARE_TEXT[incident.compare];
  const vars = { limit: incident.threshold, value: incident.value };
  return {
    title: tf(titleKey, { zone, count: incident.threshold }),
    detail: peopleDetail(incident) ?? measureDetail(incident) ?? (detailKey ? tf(detailKey, vars) : ""),
    since: tf("today.problems.since", { time: clockOn(incident.condition_since) }),
  };
}

export interface Segment {
  state: StateName;
  widthPercent: number;
  from: string;
  to: string;
}

/**
 * Cut the day so far into coloured pieces. Time with no recorded period is Unknown, never Empty.
 */
export function segments(periods: StatePeriod[], startIso: string, nowIso: string): Segment[] {
  const start = Date.parse(startIso);
  const end = Date.parse(nowIso);
  const span = end - start;
  if (span <= 0) return [];
  const out: Segment[] = [];
  let cursor = start;
  const push = (state: StateName, from: number, to: number): void => {
    if (to <= from) return;
    out.push({
      state,
      widthPercent: ((to - from) / span) * PERCENT,
      from: new Date(from).toISOString(),
      to: new Date(to).toISOString(),
    });
  };
  for (const p of periods) {
    const from = Math.max(Date.parse(p.started_at), cursor);
    const to = Math.min(p.ended_at ? Date.parse(p.ended_at) : end, end);
    push("unknown", cursor, from);
    push(p.state, from, to);
    cursor = Math.max(cursor, to);
  }
  push("unknown", cursor, end);
  return out;
}

export interface Trust {
  seen: number;
  total: number;
  unseen: string[];
}

export function trust(data: ZoneStates): Trust {
  const unseen = data.zones.filter((z) => z.state === "unknown").map((z) => z.name);
  return { seen: data.zones.length - unseen.length, total: data.zones.length, unseen };
}

/** Open problems first newest, from the open and the acknowledged lists. */
export function newestFirst(lists: Incident[][]): Incident[] {
  return lists.flat().sort((a, b) => Date.parse(b.opened_at) - Date.parse(a.opened_at));
}
