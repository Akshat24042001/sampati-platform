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
}

export const newDraft = (): Draft => ({ id: null, name: "", polygon: [], minPeople: "0", maxPeople: "" });

export const draftOf = (zone: Zone): Draft => ({
  id: zone.id,
  name: zone.name,
  polygon: zone.polygon,
  minPeople: String(zone.min_people),
  maxPeople: zone.max_people === null ? "" : String(zone.max_people),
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
