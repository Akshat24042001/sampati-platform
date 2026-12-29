"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type ApiResult } from "@/lib/api";
import type { AiUse, Codes, Levels, Limits, ProviderState } from "./logic";

const KEY = ["provider"] as const;

function need<T>(result: ApiResult<T>): T {
  if (!result.ok) throw new Error(result.error);
  return result.data;
}

type Nothing = Record<string, never>;
export interface FeatureChange {
  plan: string;
  levels: Levels;
  limits: Limits;
  password: string;
}

const saveFeatures = async (body: FeatureChange): Promise<Nothing> => need(await api<Nothing>("/provider/features", { method: "PUT", body }));
const putAccount = async ({ name, value }: { name: string; value: string }): Promise<Nothing> =>
  need(await api<Nothing>(`/provider/accounts/${name}`, { method: "PUT", body: { value } }));
const changePassword = async (body: { password: string; new_password: string }): Promise<Nothing> =>
  need(await api<Nothing>("/provider/password", { method: "POST", body }));
const newCodes = async (password: string): Promise<Codes> => need(await api<Codes>("/provider/codes", { method: "POST", body: { password } }));

export const useProviderState = () =>
  useQuery({ queryKey: KEY, queryFn: async () => need(await api<ProviderState>("/provider/state")) });

export const useAiUse = () =>
  useQuery({ queryKey: [...KEY, "ai"], queryFn: async () => need(await api<AiUse>("/provider/ai-use")) });

function useChanged<A, R>(fn: (arg: A) => Promise<R>) {
  const client = useQueryClient();
  // Features change what every screen may show, so everything is asked again.
  return useMutation({ mutationFn: fn, onSuccess: () => void client.invalidateQueries() });
}

export const useSaveFeatures = () => useChanged(saveFeatures);
export const usePutAccount = () => useChanged(putAccount);
export const useChangePassword = () => useMutation({ mutationFn: changePassword });
export const useNewCodes = () => useMutation({ mutationFn: newCodes });
