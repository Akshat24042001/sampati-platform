import type { ZoneState } from "@/features/today/types";
import type { Camera } from "./types";

export type Health = "healthy" | "cantSee" | "off" | "none";

/** Zones whose published outline sits on this camera. */
export function zonesOf(cameraId: string, zones: ZoneState[]): ZoneState[] {
  return zones.filter((z) => z.camera_id === cameraId);
}

/**
 * Health from data we already have: off when switched off, healthy when one of its zones is being
 * read, Can't see when none are. A camera with no zone has no evidence either way ("none").
 */
export function cameraHealth(camera: Camera, zones: ZoneState[]): Health {
  if (!camera.enabled) return "off";
  const own = zonesOf(camera.id, zones);
  if (own.length === 0) return "none";
  return own.some((z) => z.state !== "unknown" && z.state !== "off") ? "healthy" : "cantSee";
}
