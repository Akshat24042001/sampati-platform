"use client";

import { useQuery } from "@tanstack/react-query";
import type { components } from "@/lib/api-types";
import { API_BASE, api, type ApiResult } from "@/lib/api";
import { useAuth } from "@/stores/auth";
import { saveRule } from "@/features/rules/queries";
import { COUNT_BY, overlapShare, peopleNumber, zoneBody, type CountBy, type Draft, type Point, type Zone, type ZonesReply } from "./editor";
import { alertRule, type Typical } from "./purposes";

export class ApiFailure extends Error {}

function need<T>(result: ApiResult<T>): T {
  if (!result.ok) throw new ApiFailure(result.error);
  return result.data;
}

const zonesKey = (cameraId: string) => ["zones", cameraId] as const;

export async function fetchZones(cameraId: string): Promise<ZonesReply> {
  return need(await api<ZonesReply>(`/zones?camera_id=${cameraId}`));
}

export async function fetchFeet(cameraId: string): Promise<Point[]> {
  return need(await api<{ points: Point[] }>(`/zones/feet?camera_id=${cameraId}`)).points;
}

/** Create or change one zone in the draft. Delete is separate. */
export async function saveZone(cameraId: string, draft: Draft): Promise<Zone> {
  const body = zoneBody(draft);
  if (draft.id === null) return need(await api<Zone>("/zones", { method: "POST", body: { camera_id: cameraId, ...body } }));
  return need(await api<Zone>(`/zones/${draft.id}`, { method: "PATCH", body }));
}

/**
 * Save the zone and, when asked, its starting alert in the same draft, so one publish (and one
 * Undo) covers both.
 */
export async function saveZoneWithAlert(cameraId: string, draft: Draft, alert: boolean): Promise<Zone> {
  const zone = await saveZone(cameraId, draft);
  const people = zone.purpose === "staffed" ? zone.min_people : (zone.max_people ?? peopleNumber(draft.people) ?? 1);
  const rule = alert ? alertRule(zone.purpose, zone.id, zone.name, people) : null;
  if (rule !== null) await saveRule(null, rule);
  return zone;
}

export async function fetchTypical(zoneId: string): Promise<Typical> {
  return need(await api<Typical>(`/zones/${zoneId}/typical?days=${TYPICAL_DAYS}`));
}
export const TYPICAL_DAYS = 7;

export const useTypical = (zoneId: string | null) =>
  useQuery({ queryKey: ["zones", "typical", zoneId], queryFn: () => fetchTypical(zoneId ?? ""), enabled: zoneId !== null, retry: false });

export async function deleteZone(id: string): Promise<void> {
  const result = await api<null>(`/zones/${id}`, { method: "DELETE" });
  if (!result.ok && result.status !== 0 && result.error) throw new ApiFailure(result.error);
}

/** One frozen picture as a local address. Throws the plain reason when there is none. */
export async function fetchPicture(cameraId: string): Promise<string> {
  const token = useAuth.getState().accessToken;
  const res = await fetch(`${API_BASE}/cameras/${cameraId}/picture`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) {
    const body = (await res.json().catch(() => null)) as { error: string | null } | null;
    throw new ApiFailure(body?.error ?? res.statusText);
  }
  return URL.createObjectURL(await res.blob());
}

export const useZones = (cameraId: string | null) =>
  useQuery({ queryKey: zonesKey(cameraId ?? ""), queryFn: () => fetchZones(cameraId ?? ""), enabled: cameraId !== null });

export const useFeet = (cameraId: string | null) =>
  useQuery({ queryKey: ["feet", cameraId], queryFn: () => fetchFeet(cameraId ?? ""), enabled: cameraId !== null });

export const usePicture = (cameraId: string | null) =>
  useQuery({
    queryKey: ["picture", cameraId],
    queryFn: () => fetchPicture(cameraId ?? ""),
    enabled: cameraId !== null,
    staleTime: Infinity,
    retry: false,
  });

type Setting = components["schemas"]["SettingOut"];
export const COUNT_BY_KEY = "zone.count_by";
export const OVERLAP_KEY = "zone.body_overlap";

/** How people count as inside one zone, with the allowed range for the body share. */
export interface Counting {
  countBy: CountBy;
  overlap: number;
  min: number;
  max: number;
}

/** Used only while the settings registry does not know these keys yet (same values as the registry). */
export const COUNTING_FALLBACK: Counting = { countBy: "feet", overlap: 0.3, min: 0.05, max: 1 };

async function fetchSetting(key: string, zoneId: string | null): Promise<Setting | null> {
  const result = await api<Setting>(`/settings/${key}${zoneId ? `?zone_id=${zoneId}` : ""}`);
  return result.ok ? result.data : null;
}

const isCountBy = (v: unknown): v is CountBy => (COUNT_BY as readonly unknown[]).includes(v);

/** The counting mode in force for a zone, or the site default for a new zone. */
export async function fetchCounting(zoneId: string | null): Promise<Counting> {
  const [by, share] = await Promise.all([fetchSetting(COUNT_BY_KEY, zoneId), fetchSetting(OVERLAP_KEY, zoneId)]);
  const f = COUNTING_FALLBACK;
  return {
    countBy: isCountBy(by?.value) ? by.value : f.countBy,
    overlap: typeof share?.value === "number" ? share.value : f.overlap,
    min: share?.minimum ?? f.min,
    max: share?.maximum ?? f.max,
  };
}

export const useCounting = (zoneId: string | null) =>
  useQuery({ queryKey: ["settings", "zone-counting", zoneId], queryFn: () => fetchCounting(zoneId) });

async function putZoneSetting(key: string, zoneId: string, value: string | number): Promise<void> {
  need(await api<unknown>(`/settings/${key}`, { method: "PUT", body: { level: "zone", target_id: zoneId, value } }));
}

/** Save only what was changed in the form, at zone level. */
export async function saveCounting(zoneId: string, draft: Draft, now: Counting): Promise<void> {
  if (draft.countBy !== null && draft.countBy !== now.countBy) await putZoneSetting(COUNT_BY_KEY, zoneId, draft.countBy);
  const share = draft.overlap === null ? null : overlapShare(draft.overlap, now.min, now.max);
  if (share !== null && share !== now.overlap) await putZoneSetting(OVERLAP_KEY, zoneId, share);
}
