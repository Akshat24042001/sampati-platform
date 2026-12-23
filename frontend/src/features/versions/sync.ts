import type { components } from "@/lib/api-types";

export type VisionVersion = components["schemas"]["VisionVersionOut"];
export type SyncNote = "updated" | "late" | null;
export interface SyncState {
  /** When the published version was first seen ahead of what the cameras run, or null. */
  since: number | null;
  note: SyncNote;
}

export const NOTE_MS = 6_000;
export const START: SyncState = { since: null, note: null };

/** Cameras are behind when a version is published that vision has not loaded yet. */
export function behind(data: VisionVersion): boolean {
  return data.published !== null && (data.loaded === null || data.loaded < data.published);
}

/** One look at the status: start the clock when behind, say Updated when caught up, Late after the wait set in Settings. */
export function nextSync(prev: SyncState, data: VisionVersion, now: number): SyncState {
  if (behind(data)) {
    const since = prev.since ?? now;
    return { since, note: now - since > data.wait_seconds * 1000 ? "late" : null };
  }
  const note: SyncNote = prev.since !== null || prev.note === "updated" ? "updated" : null;
  return { since: null, note };
}
