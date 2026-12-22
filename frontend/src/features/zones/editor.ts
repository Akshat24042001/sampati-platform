import type { components } from "@/lib/api-types";

export type Point = components["schemas"]["Point"];
export type Zone = components["schemas"]["ZoneOut"];
export type ZonesReply = components["schemas"]["ZonesOut"];
export type ZoneIn = components["schemas"]["ZoneIn"];
export type ZonePatch = components["schemas"]["ZonePatch"];

export const MIN_CORNERS = 3;
const UNIT_MAX = 1;

/** The zone being drawn or edited. Numbers stay text while typing. `id` is null until first saved. */
export interface Draft {
  id: string | null;
  name: string;
  polygon: Point[];
  minPeople: string;
  maxPeople: string;
  /** How a person counts as inside. Null means not touched, so the saved setting stays. */
  countBy: CountBy | null;
  /** Share of the body that must be inside, in percent as typed. Null means not touched. */
  overlap: string | null;
}

export const COUNT_BY = ["feet", "body"] as const;
export type CountBy = (typeof COUNT_BY)[number];

export const newDraft = (): Draft => ({ id: null, name: "", polygon: [], minPeople: "0", maxPeople: "", countBy: null, overlap: null });

export const draftOf = (zone: Zone): Draft => ({
  id: zone.id,
  name: zone.name,
  polygon: zone.polygon,
  minPeople: String(zone.min_people),
  maxPeople: zone.max_people === null ? "" : String(zone.max_people),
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

const count = (text: string): number => Number.parseInt(text, 10);

export function canSave(draft: Draft): boolean {
  const min = count(draft.minPeople);
  return draft.name.trim() !== "" && draft.polygon.length >= MIN_CORNERS && Number.isInteger(min) && min >= 0;
}

/** The numbers to send. An empty "most people" box means no limit. */
export function limits(draft: Draft): { min_people: number; max_people: number | null } {
  const max = draft.maxPeople.trim() === "" ? null : count(draft.maxPeople);
  return { min_people: count(draft.minPeople), max_people: Number.isNaN(max) ? null : max };
}

export const ZONE_TYPES = ["normal", "restricted", "staffed"] as const;
export type ZoneType = (typeof ZONE_TYPES)[number];

/** People needed and allowed for each zone type. Restricted: nobody allowed. Staffed: at least one. */
export function typeLimits(type: ZoneType): Pick<Draft, "minPeople" | "maxPeople"> {
  if (type === "restricted") return { minPeople: "0", maxPeople: "0" };
  if (type === "staffed") return { minPeople: "1", maxPeople: "" };
  return { minPeople: "0", maxPeople: "" };
}

/** The type that matches the limits typed in, or null when they are custom. */
export function zoneType(draft: Draft): ZoneType | null {
  const found = ZONE_TYPES.find((type) => {
    const l = typeLimits(type);
    return l.minPeople === draft.minPeople.trim() && l.maxPeople === draft.maxPeople.trim();
  });
  return found ?? null;
}

/** The colour family of a zone. Custom limits are shown as normal. */
export function zoneTone(zone: Pick<Zone, "min_people" | "max_people">): ZoneType {
  if (zone.max_people === 0) return "restricted";
  if (zone.min_people >= 1) return "staffed";
  return "normal";
}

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
  const l = limits(draft);
  return draft.name.trim() !== saved.name || l.min_people !== saved.min_people || l.max_people !== saved.max_people ||
    JSON.stringify(draft.polygon) !== JSON.stringify(saved.polygon);
}
