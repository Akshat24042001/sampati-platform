"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type ApiResult } from "@/lib/api";
import { SITE_LEVEL, type Setting } from "./logic";

export const SETTINGS_KEY = ["settings", "all"] as const;

export class ApiFailure extends Error {}

function need<T>(result: ApiResult<T>): T {
  if (!result.ok) throw new ApiFailure(result.error);
  return result.data;
}

export async function fetchSettings(): Promise<Setting[]> {
  return need(await api<Setting[]>("/settings"));
}

export async function saveSetting(key: string, value: unknown, reason: string): Promise<void> {
  const body = { level: SITE_LEVEL, value, reason: reason.trim() || null };
  need(await api<unknown>(`/settings/${key}`, { method: "PUT", body }));
}

export async function resetSetting(key: string, reason: string): Promise<void> {
  const why = reason.trim() ? `&reason=${encodeURIComponent(reason.trim())}` : "";
  need(await api<unknown>(`/settings/${key}?level=${SITE_LEVEL}${why}`, { method: "DELETE" }));
}

export const useSettings = () => useQuery({ queryKey: SETTINGS_KEY, queryFn: fetchSettings });

export function useChangeSetting() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (v: { key: string; value: unknown; reason: string } | { key: string; reset: true; reason: string }) =>
      "reset" in v ? resetSetting(v.key, v.reason) : saveSetting(v.key, v.value, v.reason),
    onSuccess: () => client.invalidateQueries({ queryKey: SETTINGS_KEY }),
  });
}
