import type { components } from "@/lib/api-types";

export type Point = components["schemas"]["Point"];
export type Zone = components["schemas"]["ZoneOut"];
export type ZonesReply = components["schemas"]["ZonesOut"];
export type ZoneIn = components["schemas"]["ZoneIn"];
export type ZonePatch = components["schemas"]["ZonePatch"];

export const MIN_CORNERS = 3;
const UNIT_MAX = 1;

export const PURPOSES = ["watch", "restricted", "staffed", "keep_clear", "no_lone", "capacity", "ignore"] as const;
export type Purpose = Zone["purpose"];
/** Purposes that take a number: staffed (at least N, empty means 1) and capacity (at most N, needed). */
export const PEOPLE_PURPOSES: readonly Purpose[] = ["staffed", "capacity"];

/** The zone being drawn or edited. The number stays text while typing. `id` is null until first saved. */
export interface Draft {
  id: string | null;
  name: string;
  polygon: Point[];
  purpose: Purpose;
  /** The purpose's number as typed (staffed: at least, capacity: at most). Empty when not needed. */
  people: string;
  /** How a person counts as inside. Null means not touched, so the saved setting stays. */
  countBy: CountBy | null;
  /** Share of the body that must be inside, in percent as typed. Null means not touched. */
  overlap: string | null;
}

export const COUNT_BY = ["feet", "body"] as const;
export type CountBy = (typeof COUNT_BY)[number];

export const newDraft = (purpose: Purpose = "watch"): Draft => ({ id: null, name: "", polygon: [], purpose, people: "", countBy: null, overlap: null });

/** The number a saved zone has for its purpose. */
export function peopleOf(zone: Pick<Zone, "purpose" | "min_people" | "max_people">): string {
  if (zone.purpose === "staffed") return String(zone.min_people);
  if (zone.purpose === "capacity" && zone.max_people !== null) return String(zone.max_people);
  return "";
}

export const draftOf = (zone: Zone): Draft => ({
  id: zone.id,
  name: zone.name,
  polygon: zone.polygon,
  purpose: zone.purpose,
  people: peopleOf(zone),
  countBy: null,
  overlap: null,
});

const clamp = (n: number): number => Math.min(UNIT_MAX, Math.max(0, n));
const unit = (p: Point): Point => ({ x: clamp(p.x), y: clamp(p.y) });

/** A click or touch as a fraction of the picture. */
export function toFraction(rect: { left: number; top: number; width: number; height: number }, x: number, y: number): Point {
  return unit({ x: (x - rect.left) / rect.width, y: (y - rect.top) / rect.height });
}

export const addCorner = (points: Point[], p: Point): Point[] => [...points, unit(p)];

export const moveCorner = (points: Point[], index: number, p: Point): Point[] =>
  points.map((old, i) => (i === index ? unit(p) : old));

export const removeCorner = (points: Point[], index: number): Point[] => points.filter((_, i) => i !== index);

const count = (text: string): number => Number(text.trim());
export const MAX_PEOPLE = 200;

/** The typed number when it is a whole number from 1 to the limit, else null. */
export function peopleNumber(text: string): number | null {
  const n = count(text);
  return text.trim() !== "" && Number.isInteger(n) && n >= 1 && n <= MAX_PEOPLE ? n : null;
}

/** True when the purpose's number is fine: not needed, left empty for staffed (means 1), or valid. */
export function peopleOk(draft: Pick<Draft, "purpose" | "people">): boolean {
  if (!PEOPLE_PURPOSES.includes(draft.purpose)) return true;
  if (draft.people.trim() === "") return draft.purpose === "staffed";
  return peopleNumber(draft.people) !== null;
}

export function canSave(draft: Draft): boolean {
  return draft.name.trim() !== "" && draft.polygon.length >= MIN_CORNERS && peopleOk(draft);
}

/** What is sent for a zone. The server sets people needed and allowed from the purpose (D47). */
export function zoneBody(draft: Draft): { name: string; polygon: Point[]; purpose: Purpose; people: number | null } {
  const people = PEOPLE_PURPOSES.includes(draft.purpose) ? peopleNumber(draft.people) : null;
  return { name: draft.name.trim(), polygon: draft.polygon, purpose: draft.purpose, people };
}

/** Zone types before D47, kept for screens that still read people needed and allowed as text. */
export const ZONE_TYPES = ["normal", "restricted", "staffed"] as const;
export type ZoneType = (typeof ZONE_TYPES)[number];

export function typeLimits(type: ZoneType): { minPeople: string; maxPeople: string } {
  if (type === "restricted") return { minPeople: "0", maxPeople: "0" };
  if (type === "staffed") return { minPeople: "1", maxPeople: "" };
  return { minPeople: "0", maxPeople: "" };
}

export function zoneType(draft: { name: string; minPeople?: string; maxPeople?: string }): ZoneType | null {
  const min = (draft.minPeople ?? "0").trim();
  const max = (draft.maxPeople ?? "").trim();
  return ZONE_TYPES.find((type) => typeLimits(type).minPeople === min && typeLimits(type).maxPeople === max) ?? null;
}

/** Colour families on the picture. Ignore areas are grey and hatched. */
export type ZoneTone = "normal" | "restricted" | "staffed" | "ignore";
const TONE: Record<Purpose, ZoneTone> = {
  watch: "normal", restricted: "restricted", keep_clear: "restricted", staffed: "staffed", no_lone: "staffed", capacity: "staffed", ignore: "ignore",
};
export const zoneTone = (zone: Pick<Zone, "purpose">): ZoneTone => TONE[zone.purpose];

/** Where the name chip sits: the top-left corner of the box around the shape. */
export function labelSpot(polygon: Point[]): Point {
  if (polygon.length === 0) return { x: 0, y: 0 };
  return { x: Math.min(...polygon.map((p) => p.x)), y: Math.min(...polygon.map((p) => p.y)) };
}

/** How near the first corner a click must be to close the shape, as a fraction of the picture. */
export const CLOSE_RADIUS = 0.03;

/** True when a click lands on the first corner of a shape that already has enough corners. */
export function closesShape(points: Point[], p: Point, radius: number = CLOSE_RADIUS): boolean {
  if (points.length < MIN_CORNERS) return false;
  return Math.hypot(points[0].x - p.x, points[0].y - p.y) <= radius;
}

/** A double-click also adds two clicks. Drop corners that sit on the one before. */
export function finishShape(points: Point[], radius: number = CLOSE_RADIUS / 2): Point[] {
  return points.filter((p, i) => i === 0 || Math.hypot(p.x - points[i - 1].x, p.y - points[i - 1].y) > radius);
}

/** The people rule of a zone in a few words, for the list. */
export function summary(zone: Pick<Zone, "min_people" | "max_people">): { key: SummaryKey; vars: Record<string, number> } {
  const { min_people: min, max_people: max } = zone;
  if (max === 0) return { key: "none", vars: {} };
  if (max === null) return min > 0 ? { key: "atLeast", vars: { n: min } } : { key: "free", vars: {} };
  return min > 0 ? { key: "range", vars: { min, max } } : { key: "atMost", vars: { n: max } };
}
export type SummaryKey = "none" | "atLeast" | "atMost" | "range" | "free";

/** Rules that watch this zone. A zone cannot be removed while any rule uses it. */
export function rulesUsingZone<R extends { zone_ids: string[] }>(rules: R[], zoneId: string): R[] {
  return rules.filter((r) => r.zone_ids.includes(zoneId));
}

/** Percent as typed, turned into the 0 to 1 share the setting keeps. Null when it is not a number in range. */
export function overlapShare(text: string, min: number, max: number): number | null {
  const n = Number(text.trim()) / PERCENT;
  return text.trim() === "" || !Number.isFinite(n) || n < min || n > max ? null : n;
}
export const PERCENT = 100;

/** True when the zone itself changed, not only how people count. Unchanged zones are not saved again. */
export function zoneChanged(draft: Draft, saved: Zone | undefined): boolean {
  if (saved === undefined) return true;
  return draft.name.trim() !== saved.name || draft.purpose !== saved.purpose || draft.people.trim() !== peopleOf(saved) ||
    JSON.stringify(draft.polygon) !== JSON.stringify(saved.polygon);
}

/** Saved zones in list order: Ignore areas last. */
export const listOrder = (zones: Zone[]): Zone[] => [...zones.filter((z) => z.purpose !== "ignore"), ...zones.filter((z) => z.purpose === "ignore")];
