"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { components } from "@/lib/api-types";
import { API_BASE, api, type ApiResult } from "@/lib/api";
import { useAuth } from "@/stores/auth";

export type PpeItem = components["schemas"]["PpeItemOut"];
export type PpeItemIn = components["schemas"]["PpeItemIn"];
export type PpeItemPatch = components["schemas"]["PpeItemPatch"];
export type PpeTest = components["schemas"]["PpeTestOut"];
export type BodyArea = PpeItem["body_area"];
export const BODY_AREAS: BodyArea[] = ["head", "torso", "feet", "hands", "any"];
export const MANAGE_PERMISSION = "ppe.manage";

const ITEMS_KEY = ["ppe", "items"] as const;
/** How often the screen asks whether vision has answered a test, and when it gives up. */
export const TEST_POLL_MS = 2000;
export const TEST_GIVE_UP_MS = 60_000;

export class ApiFailure extends Error {}

function need<T>(result: ApiResult<T>): T {
  if (!result.ok) throw new ApiFailure(result.error);
  return result.data;
}

export const fetchItems = async (): Promise<PpeItem[]> => need(await api<PpeItem[]>("/ppe/items"));

export async function saveItem(id: string | null, body: PpeItemIn | PpeItemPatch): Promise<PpeItem> {
  if (id === null) return need(await api<PpeItem>("/ppe/items", { method: "POST", body }));
  return need(await api<PpeItem>(`/ppe/items/${id}`, { method: "PATCH", body }));
}

export const startTest = async (cameraId: string, itemIds: string[]): Promise<PpeTest> =>
  need(await api<PpeTest>("/ppe/test", { method: "POST", body: { camera_id: cameraId, item_ids: itemIds } }));

export const fetchTest = async (id: string): Promise<PpeTest> => need(await api<PpeTest>(`/ppe/test/${id}`));

/** The test picture as a local address (it needs the login header, so an image tag cannot fetch it). */
export async function fetchPicture(id: string): Promise<string> {
  const token = useAuth.getState().accessToken;
  const res = await fetch(`${API_BASE}/ppe/test/${id}/picture`, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
  if (!res.ok) throw new ApiFailure(res.statusText);
  return URL.createObjectURL(await res.blob());
}

export const usePpeItems = (enabled = true) => useQuery({ queryKey: ITEMS_KEY, queryFn: fetchItems, enabled });

export function useSaveItem() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (v: { id: string | null; body: PpeItemIn | PpeItemPatch }) => saveItem(v.id, v.body),
    onSuccess: () => void client.invalidateQueries({ queryKey: ITEMS_KEY }),
  });
}

/** Polls a running test until vision answers. */
export const useTest = (id: string | null) =>
  useQuery({
    queryKey: ["ppe", "test", id],
    queryFn: () => fetchTest(id ?? ""),
    enabled: id !== null,
    refetchInterval: (q) => (q.state.data?.status === "pending" ? TEST_POLL_MS : false),
    // Keep asking while the admin looks at another tab, so the answer is there when they come back.
    refetchIntervalInBackground: true,
  });

/** True once a test started at `startedAt` (ms) has waited longer than the screen gives it. */
export const gaveUp = (startedAt: number | null, now: number): boolean => startedAt !== null && now - startedAt > TEST_GIVE_UP_MS;

export const usePicture = (id: string | null, ready: boolean) =>
  useQuery({ queryKey: ["ppe", "picture", id], queryFn: () => fetchPicture(id ?? ""), enabled: id !== null && ready, staleTime: Infinity, retry: false });
