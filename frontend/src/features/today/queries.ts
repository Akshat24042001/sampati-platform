"use client";

import { useEffect } from "react";
import { useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";
import { api, API_BASE, type ApiResult } from "@/lib/api";
import { useAuth } from "@/stores/auth";
import { newestFirst } from "./format";
import type { Incident, ZoneStates } from "./types";

export const PROBLEMS_KEY = ["today", "problems"] as const;
export const ZONES_KEY = ["today", "zones"] as const;
const PAGE_SIZE = 100;
/** Refetch every 10 s, so a silent live channel never leaves a stale screen. Same as VISION_HEARTBEAT_SECONDS in contracts/vision.py. */
export const REFETCH_SECONDS = 10;
export const REFETCH_MS = REFETCH_SECONDS * 1000;

interface Page {
  items: Incident[];
}

export class ApiFailure extends Error {}

function need<T>(result: ApiResult<T>): T {
  if (!result.ok) throw new ApiFailure(result.error);
  return result.data;
}

/** Open and acknowledged incidents, newest first. */
export async function fetchProblems(): Promise<Incident[]> {
  const lists = await Promise.all(
    ["open", "acknowledged"].map(async (status) =>
      need(await api<Page>(`/incidents?status=${status}&page_size=${PAGE_SIZE}`)).items,
    ),
  );
  return newestFirst(lists);
}

export async function fetchZoneStates(): Promise<ZoneStates> {
  return need(await api<ZoneStates>("/zones/states"));
}

/** Acknowledge one incident. The key makes a repeated click change nothing. */
export async function acknowledge(id: string, key: string = crypto.randomUUID()): Promise<Incident> {
  return need(await api<Incident>(`/incidents/${id}/acknowledge`, { method: "POST", idempotencyKey: key }));
}

export function problemsOptions() {
  return { queryKey: PROBLEMS_KEY, queryFn: fetchProblems, refetchInterval: REFETCH_MS };
}

export function zonesOptions() {
  return { queryKey: ZONES_KEY, queryFn: fetchZoneStates, refetchInterval: REFETCH_MS };
}

export function useProblems() {
  return useQuery(problemsOptions());
}

export function useZoneStates() {
  return useQuery(zonesOptions());
}

export function useAcknowledge() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => acknowledge(id),
    onSuccess: () => client.invalidateQueries({ queryKey: PROBLEMS_KEY }),
  });
}

export function refreshToday(client: QueryClient): void {
  void client.invalidateQueries({ queryKey: ["today"] });
}

/** Listen to /live and refetch Today on every event. EventSource cannot send headers, so the token goes in the URL. */
export function useLive(): void {
  const client = useQueryClient();
  const token = useAuth((s) => s.accessToken);
  useEffect(() => {
    if (!token || typeof EventSource === "undefined") return;
    const source = new EventSource(`${API_BASE}/live?token=${encodeURIComponent(token)}`);
    const onEvent = (): void => refreshToday(client);
    for (const kind of ["incident", "zone_state", "camera_health"]) source.addEventListener(kind, onEvent);
    return () => source.close();
  }, [token, client]);
}
