/** Addresses that join the Cameras, Zones and Rules screens. Query strings, so the static export works. */

export function zonesHref(cameraId: string, add = false): string {
  return `/zones/?camera=${encodeURIComponent(cameraId)}${add ? "&add=1" : ""}`;
}

export function rulesHref(zoneKey: string, add = false): string {
  return `/rules/?zone=${encodeURIComponent(zoneKey)}${add ? "&add=1" : ""}`;
}

export function zoneParams(params: { get(name: string): string | null }): { camera: string | null; zone: string | null; add: boolean } {
  return { camera: params.get("camera"), zone: params.get("zone"), add: params.get("add") === "1" };
}
