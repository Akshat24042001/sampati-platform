import type { components } from "@/lib/api-types";
import { limitOf, type Levels } from "./logic";

export type LibraryItem = components["schemas"]["UseCaseOut"];
/** Use case id to the typed number of cameras. Empty text is no limit. */
export type Sold = Record<string, string>;

export const KIT = "people_missing_ppe";
const KIT_ON = "edit";

export const soldOf = (saved: Record<string, number | null> | null | undefined): Sold | null =>
  saved ? Object.fromEntries(Object.entries(saved).map(([id, n]) => [id, n === null ? "" : String(n)])) : null;

export const packsOf = (library: LibraryItem[]): string[] => [...new Set(library.flatMap((u) => u.packs))].sort((a, b) => a.localeCompare(b));

/** Every pack's use cases ticked, or taken off when they all were. Kept numbers stay. */
export function togglePack(sold: Sold, library: LibraryItem[], pack: string): Sold {
  const ids = library.filter((u) => !u.retired && u.packs.includes(pack)).map((u) => u.id);
  if (ids.every((id) => id in sold)) return Object.fromEntries(Object.entries(sold).filter(([id]) => !ids.includes(id)));
  return { ...Object.fromEntries(ids.map((id) => [id, ""])), ...sold };
}

const isKit = (library: LibraryItem[], id: string): boolean => library.some((u) => u.id === id && u.measure === KIT);

/** Safety kit use cases and the Safety kit switch always go together. */
export function kitFollowsTicks(levels: Levels, before: Sold, after: Sold, library: LibraryItem[]): Levels {
  const had = Object.keys(before).some((id) => isKit(library, id));
  const has = Object.keys(after).some((id) => isKit(library, id));
  return had === has ? levels : { ...levels, ppe: has ? KIT_ON : "off" };
}

export const ticksFollowKit = (sold: Sold, levels: Levels, library: LibraryItem[]): Sold =>
  levels.ppe === KIT_ON ? sold : Object.fromEntries(Object.entries(sold).filter(([id]) => !isKit(library, id)));

/** What is sent, or undefined while a number is not right. */
export function soldBody(sold: Sold): Record<string, number | null> | undefined {
  const out: Record<string, number | null> = {};
  for (const [id, typed] of Object.entries(sold)) {
    const cameras = limitOf(typed);
    if (cameras === undefined) return undefined;
    out[id] = cameras;
  }
  return out;
}

export interface Total {
  rupees: number;
  /** Ticked use cases without a price, so the total is never taken as complete. */
  unpriced: number;
}

/** Price times cameras. Without a number of cameras, all the site's cameras count. */
export function monthlyTotal(sold: Sold, library: LibraryItem[], siteCameras: number): Total {
  let rupees = 0;
  let unpriced = 0;
  for (const use of library) {
    const typed = sold[use.id];
    if (typed === undefined) continue;
    if (use.price == null) unpriced += 1;
    else rupees += use.price * (limitOf(typed) ?? siteCameras);
  }
  return { rupees, unpriced };
}

export const rupees = (n: number): string => `Rs ${n.toLocaleString("en-IN")}`;
