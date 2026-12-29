import type { ZoneState } from "@/features/today/types";
import { clockOn } from "@/features/today/format";
import { tf, type TextKey } from "@/lib/i18n";
import type { components } from "@/lib/api-types";
import type { Camera } from "./types";

export type CameraStatus = components["schemas"]["CameraStatusOut"];
export type CamerasStatus = components["schemas"]["CamerasStatusOut"];
export type Health = "healthy" | "weak" | "reconnecting" | "cantSee" | "starting" | "off" | "none";

/** Zones whose published outline sits on this camera. */
export function zonesOf(cameraId: string, zones: ZoneState[]): ZoneState[] {
  return zones.filter((z) => z.camera_id === cameraId);
}

/**
 * Health as the server judged it (D67), so it holds still through short drops. A camera that has not
 * been watched yet and has no zone says "No zone yet". Without an answer there is no claim.
 */
export function cameraHealth(camera: Camera, status: CameraStatus | undefined, zones: ZoneState[]): Health {
  if (!camera.enabled) return "off";
  if (!status) return "none";
  if (status.status === "starting" && zonesOf(camera.id, zones).length === 0) return "none";
  return status.status === "cannot_see" ? "cantSee" : status.status;
}

const WHY: Record<string, TextKey> = {
  no_frames: "cameras.why.no_frames",
  dark: "cameras.why.dark",
  frozen: "cameras.why.frozen",
  blurred: "cameras.why.blurred",
  moved: "cameras.why.moved",
  blocked: "cameras.why.blocked",
};

/** Whether "This is the new normal view" can help: the view changed, and it may have been on purpose. */
export function viewChanged(status: CameraStatus | undefined): boolean {
  return status?.status === "cannot_see" && (status.reason === "blocked" || status.reason === "moved");
}

/** One plain line under the camera's name: what is wrong and since when. Null when nothing is. */
export function healthDetail(status: CameraStatus | undefined, minutes: number): string | null {
  if (!status) return null;
  if (status.status === "weak") return tf("cameras.drops", { count: status.drops ?? 0, minutes });
  const why = status.reason ? WHY[status.reason] : undefined;
  return status.status === "cannot_see" && why && status.since ? tf(why, { time: clockOn(status.since) }) : null;
}
