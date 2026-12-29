"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type ApiResult } from "@/lib/api";
import type { Permit, PermitIn } from "./logic";

export const MANAGE_PERMISSION = "permits.manage";
const PERMITS_KEY = ["permits"] as const;
/** Time left is shown in minutes, so a look every 30 s keeps it fresh and catches expiry. */
const REFRESH_MS = 30_000;

export class PermitFailure extends Error {}

function need<T>(result: ApiResult<T>): T {
  if (!result.ok) throw new PermitFailure(result.error);
  return result.data;
}

export const fetchPermits = async (): Promise<Permit[]> => need(await api<Permit[]>("/permits"));
export const openPermit = async (body: PermitIn): Promise<Permit> => need(await api<Permit>("/permits", { method: "POST", body }));
export const closePermit = async (id: string): Promise<Permit> =>
  need(await api<Permit>(`/permits/${id}/close`, { method: "POST", body: {} }));

export const usePermits = () => useQuery({ queryKey: PERMITS_KEY, queryFn: fetchPermits, refetchInterval: REFRESH_MS });

function useChanged<A>(fn: (arg: A) => Promise<Permit>) {
  const client = useQueryClient();
  return useMutation({ mutationFn: fn, onSuccess: () => void client.invalidateQueries({ queryKey: PERMITS_KEY }) });
}

export const useOpenPermit = () => useChanged(openPermit);
export const useClosePermit = () => useChanged(closePermit);
