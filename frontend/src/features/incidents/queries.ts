"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { API_BASE, api, type ApiResult } from "@/lib/api";
import { PROBLEMS_KEY } from "@/features/today/queries";
import type { Incident } from "@/features/today/types";
import { useAuth } from "@/stores/auth";

export const PAGE_SIZE = 20;
export const STATUSES = ["open", "acknowledged", "resolved"] as const;
export type Status = (typeof STATUSES)[number];
export const MARKS = ["real", "false_alert", "unsure"] as const;
export type Mark = (typeof MARKS)[number];
export type Action = "acknowledge" | "resolve" | Mark;

export interface IncidentPage {
  items: Incident[];
  total: number;
  page: number;
  page_size: number;
}

export class ApiFailure extends Error {}

function need<T>(result: ApiResult<T>): T {
  if (!result.ok) throw new ApiFailure(result.error);
  return result.data;
}

/** `q` searches zone and rule names on the server, across all pages. */
export async function fetchPage(status: Status, page: number, q = ""): Promise<IncidentPage> {
  const search = q.trim() ? `&q=${encodeURIComponent(q.trim())}` : "";
  return need(await api<IncidentPage>(`/incidents?status=${status}&page=${page}&page_size=${PAGE_SIZE}${search}`));
}

/** One alert by id. `null` when there is no such alert (422 is an id that is not even well formed). */
export async function fetchOne(id: string): Promise<Incident | null> {
  const result = await api<Incident>(`/incidents/${encodeURIComponent(id)}`);
  if (!result.ok && (result.status === 404 || result.status === 422)) return null;
  return need(result);
}

/** The blurred snapshot as a local address. Throws when there is none. */
export async function fetchSnapshot(id: string): Promise<string> {
  const token = useAuth.getState().accessToken;
  const res = await fetch(`${API_BASE}/incidents/${id}/snapshot`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) throw new ApiFailure(res.statusText);
  return URL.createObjectURL(await res.blob());
}

/** One change. The key makes a repeated click change nothing. */
export async function act(id: string, action: Action, key: string = crypto.randomUUID()): Promise<Incident> {
  const isMark = action !== "acknowledge" && action !== "resolve";
  const path = `/incidents/${id}/${isMark ? "mark" : action}`;
  const body = isMark ? { mark: action } : undefined;
  return need(await api<Incident>(path, { method: "POST", body, idempotencyKey: key }));
}

export const useIncidentPage = (status: Status, page: number, q = "") =>
  useQuery({ queryKey: ["incidents", status, page, q.trim()], queryFn: () => fetchPage(status, page, q), placeholderData: keepPreviousData });

export const useIncident = (id: string | null) =>
  useQuery({ queryKey: ["incidents", "one", id], queryFn: () => fetchOne(id ?? ""), enabled: id !== null });

export const useSnapshot = (id: string | null) =>
  useQuery({ queryKey: ["snapshot", id], queryFn: () => fetchSnapshot(id ?? ""), enabled: id !== null, staleTime: Infinity, retry: false });

export function useAct() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (v: { id: string; action: Action }) => act(v.id, v.action),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["incidents"] });
      void client.invalidateQueries({ queryKey: PROBLEMS_KEY });
    },
  });
}
