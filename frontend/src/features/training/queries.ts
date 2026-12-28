"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { components } from "@/lib/api-types";
import { API_BASE, api, type ApiResult } from "@/lib/api";
import { serverText } from "@/lib/i18n";
import { useAuth } from "@/stores/auth";

export type Collection = components["schemas"]["CollectionOut"];
export type CollectionIn = components["schemas"]["CollectionIn"];
export type Sample = components["schemas"]["SampleOut"];
export type Check = components["schemas"]["CheckOut"];
export type CheckResult = components["schemas"]["CheckResult"];
export type Mark = Sample["labels"][string];

export const TRAINING_PERMISSION = "training.manage";
const KEY = ["training"] as const;
const COLLECTIONS_KEY = [...KEY, "collections"] as const;
const CHECK_KEY = [...KEY, "check"] as const;
/** Collections fill while the window is open, so the list looks again every 15 s. */
const COLLECTIONS_POLL_MS = 15_000;
/** How often the screen asks whether vision has finished a check. */
const CHECK_POLL_MS = 2000;

export class TrainingFailure extends Error {}

function need<T>(result: ApiResult<T>): T {
  if (!result.ok) throw new TrainingFailure(result.error);
  return result.data;
}

function authHeader(): Record<string, string> {
  const token = useAuth.getState().accessToken;
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function errorOf(res: Response): Promise<string> {
  try {
    const body = (await res.json()) as { error?: string | null };
    return serverText(body.error ?? res.statusText);
  } catch {
    return res.statusText;
  }
}

export const fetchCollections = async (): Promise<Collection[]> => need(await api<Collection[]>("/training/collections"));
export const fetchSamples = async (id: string): Promise<Sample[]> => need(await api<Sample[]>(`/training/collections/${id}/samples`));
export const createCollection = async (body: CollectionIn): Promise<Collection> =>
  need(await api<Collection>("/training/collections", { method: "POST", body }));
export const stopCollection = async (id: string): Promise<Collection> =>
  need(await api<Collection>(`/training/collections/${id}/stop`, { method: "POST" }));
export const setMark = async (sampleId: string, itemId: string, value: Mark | null): Promise<Sample> =>
  need(await api<Sample>(`/training/samples/${sampleId}/labels`, { method: "PUT", body: { item_id: itemId, value } }));
export const startCheck = async (): Promise<Check> => need(await api<Check>("/training/checks", { method: "POST" }));
export const fetchLatestCheck = async (): Promise<Check | null> => need(await api<Check[]>("/training/checks"))[0] ?? null;
export const applyBest = async (id: string): Promise<number> =>
  need(await api<{ level: number }>(`/training/checks/${id}/apply`, { method: "POST" })).level;

/** One picture file as the raw body: the API takes no form fields. */
export async function uploadPicture(collectionId: string, file: File): Promise<Sample> {
  const res = await fetch(`${API_BASE}/training/collections/${collectionId}/pictures`, {
    method: "POST",
    headers: { ...authHeader(), "Content-Type": file.type || "application/octet-stream" },
    body: file,
  });
  if (!res.ok) throw new TrainingFailure(await errorOf(res));
  return ((await res.json()) as { data: Sample }).data;
}

/** The unblurred cut-out as a local address. It needs the login header and is never cached. */
export async function fetchPicture(sampleId: string): Promise<string> {
  const res = await fetch(`${API_BASE}/training/samples/${sampleId}/picture`, { headers: authHeader(), cache: "no-store" });
  if (!res.ok) throw new TrainingFailure(await errorOf(res));
  return URL.createObjectURL(await res.blob());
}

/** Download the marked pictures as a zip, through the login header. */
export async function downloadExport(collectionId: string | null): Promise<void> {
  const query = collectionId ? `?collection_id=${collectionId}` : "";
  const res = await fetch(`${API_BASE}/training/export${query}`, { headers: authHeader(), cache: "no-store" });
  if (!res.ok) throw new TrainingFailure(await errorOf(res));
  const url = URL.createObjectURL(await res.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = "sampati-training.zip";
  link.click();
  URL.revokeObjectURL(url);
}

export const useCollections = (enabled: boolean) =>
  useQuery({ queryKey: COLLECTIONS_KEY, queryFn: fetchCollections, enabled, refetchInterval: COLLECTIONS_POLL_MS });

export const useSamples = (id: string | null) =>
  useQuery({ queryKey: [...KEY, "samples", id], queryFn: () => fetchSamples(id ?? ""), enabled: id !== null });

export const usePicture = (sampleId: string | null) =>
  useQuery({ queryKey: [...KEY, "picture", sampleId], queryFn: () => fetchPicture(sampleId ?? ""), enabled: sampleId !== null, staleTime: Infinity, gcTime: 0, retry: false });

export const useLatestCheck = (enabled: boolean) =>
  useQuery({
    queryKey: CHECK_KEY,
    queryFn: fetchLatestCheck,
    enabled,
    refetchInterval: (q) => (q.state.data?.status === "pending" ? CHECK_POLL_MS : false),
  });

function useRefresh() {
  const client = useQueryClient();
  return () => void client.invalidateQueries({ queryKey: KEY });
}

export function useCreateCollection() {
  const refresh = useRefresh();
  return useMutation({ mutationFn: createCollection, onSuccess: refresh });
}

export function useStopCollection() {
  const refresh = useRefresh();
  return useMutation({ mutationFn: stopCollection, onSuccess: refresh });
}

export function useUpload() {
  const refresh = useRefresh();
  return useMutation({ mutationFn: (v: { id: string; file: File }) => uploadPicture(v.id, v.file), onSuccess: refresh });
}

export function useStartCheck() {
  const refresh = useRefresh();
  return useMutation({ mutationFn: startCheck, onSuccess: refresh });
}

export function useApplyBest() {
  return useMutation({ mutationFn: applyBest });
}

/** Marks change one sample in the cached list, so the screen does not reload every picture. */
export function useSetMark(collectionId: string | null) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (v: { sampleId: string; itemId: string; value: Mark | null }) => setMark(v.sampleId, v.itemId, v.value),
    onSuccess: (sample) => {
      client.setQueryData<Sample[]>([...KEY, "samples", collectionId], (old) => old?.map((s) => (s.id === sample.id ? sample : s)));
      void client.invalidateQueries({ queryKey: COLLECTIONS_KEY });
    },
  });
}
