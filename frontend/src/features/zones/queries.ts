"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { API_BASE, api, type ApiResult } from "@/lib/api";
import { useAuth } from "@/stores/auth";
import { limits, type Draft, type Point, type Zone, type ZonesReply } from "./editor";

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
  const body = { name: draft.name.trim(), polygon: draft.polygon, ...limits(draft) };
  if (draft.id === null) return need(await api<Zone>("/zones", { method: "POST", body: { camera_id: cameraId, ...body } }));
  return need(await api<Zone>(`/zones/${draft.id}`, { method: "PATCH", body }));
}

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

export function useSaveZone(cameraId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (draft: Draft) => saveZone(cameraId, draft),
    onSuccess: () => Promise.all([client.invalidateQueries({ queryKey: zonesKey(cameraId) }), client.invalidateQueries({ queryKey: ["versions"] })]),
  });
}

export function useDeleteZone(cameraId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => deleteZone(id),
    onSuccess: () => Promise.all([client.invalidateQueries({ queryKey: zonesKey(cameraId) }), client.invalidateQueries({ queryKey: ["versions"] })]),
  });
}
