import type { components } from "@/lib/api-types";

export type Point = components["schemas"]["Point"];
export type Zone = components["schemas"]["ZoneOut"];
export type ZonesReply = components["schemas"]["ZonesOut"];
export type ZoneIn = components["schemas"]["ZoneIn"];
export type ZonePatch = components["schemas"]["ZonePatch"];

export const MIN_CORNERS = 3;
const UNIT_MAX = 1;

/** The area being drawn or edited. A zone is only an area (D51); rules say what should happen there. */
export interface Draft {
  id: string | null;
  name: string;
  polygon: Point[];
  /** People here are never counted (an area that is not yours). */
  ignored: boolean;
  /** How a person counts as inside. Null means not touched, so the saved setting stays. */
  countBy: CountBy | null;
  /** Share of the body that must be inside, in percent as typed. Null means not touched. */
  overlap: string | null;
}

export const COUNT_BY = ["feet", "body"] as const;
export type CountBy = (typeof COUNT_BY)[number];

export const newDraft = (): Draft => ({ id: null, name: "", polygon: [], ignored: false, countBy: null, overlap: null });

export const draftOf = (zone: Zone): Draft => ({
  id: zone.id,
  name: zone.name,
  polygon: zone.polygon,
  ignored: zone.ignored,
  countBy: null,
  overlap: null,
});

export function canSave(draft: Draft): boolean {
  return draft.name.trim() !== "" && draft.polygon.length >= MIN_CORNERS;
}

/** What is sent for a zone: only the area, its name and whether it is ignored. */
export function zoneBody(draft: Draft): { name: string; polygon: Point[]; ignored: boolean } {
  return { name: draft.name.trim(), polygon: draft.polygon, ignored: draft.ignored };
}

/** "Area 2": the next free plain name for a new area. */
export function suggestName(base: string, taken: string[]): string {
  let n = 1;
  while (taken.includes(`${base} ${n}`)) n += 1;
  return `${base} ${n}`;
}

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

/**
 * Colours on the picture: every area in one neutral colour, red when a rule says nobody is allowed
 * ("more than 0 people"), hatched grey when ignored.
 */
export type ZoneTone = "normal" | "nobody" | "ignore";
export function zoneTone(zone: Pick<Zone, "ignored">, nobody: boolean): ZoneTone {
  if (zone.ignored) return "ignore";
  return nobody ? "nobody" : "normal";
}

const ZONE_MEASURE = "people_in_zone";

/** Zone ids with a rule "more than 0 people" on them: nobody is allowed there. */
export function nobodyZones(rules: { measure: string; compare: string; value: number; zone_ids: string[] }[]): Set<string> {
  const out = new Set<string>();
  for (const r of rules) if (r.measure === ZONE_MEASURE && r.compare === "gt" && r.value === 0) r.zone_ids.forEach((z) => out.add(z));
  return out;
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
  return draft.name.trim() !== saved.name || draft.ignored !== saved.ignored ||
    JSON.stringify(draft.polygon) !== JSON.stringify(saved.polygon);
}

/** Saved zones in list order: Ignore areas last. */
export const listOrder = (zones: Zone[]): Zone[] => [...zones.filter((z) => !z.ignored), ...zones.filter((z) => z.ignored)];
