"use client";

import { useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import type { components } from "@/lib/api-types";
import { api, type ApiResult } from "@/lib/api";
import type { RuleBody, Rule, RulesReply } from "./sentence";

export type Version = components["schemas"]["VersionOut"];
export type Changes = components["schemas"]["ChangesOut"];
type ZoneList = components["schemas"]["ZonesOut"];

export class ApiFailure extends Error {}

function need<T>(result: ApiResult<T>): T {
  if (!result.ok) throw new ApiFailure(result.error);
  return result.data;
}

/** A reply whose data is null (delete, discard) is still a success when the status is fine. */
function done(result: ApiResult<null>): void {
  if (!result.ok && result.status >= 400) throw new ApiFailure(result.error);
  if (!result.ok && result.status === 0) throw new ApiFailure(result.error);
}

const RULES_KEY = ["rules", "edit"] as const;
const VERSIONS_KEY = ["versions"] as const;
const CHANGES_KEY = ["versions", "changes"] as const;

export const fetchRules = async (): Promise<RulesReply> => need(await api<RulesReply>("/rules/edit"));
export const fetchVersions = async (): Promise<Version[]> => need(await api<Version[]>("/versions"));
export const fetchChanges = async (): Promise<Changes> => need(await api<Changes>("/versions/draft/changes"));

export async function saveRule(id: string | null, body: RuleBody): Promise<Rule> {
  if (id === null) return need(await api<Rule>("/rules", { method: "POST", body }));
  return need(await api<Rule>(`/rules/${id}`, { method: "PUT", body }));
}

export const deleteRule = async (id: string): Promise<void> => done(await api<null>(`/rules/${id}`, { method: "DELETE" }));
export const publishDraft = async (note: string): Promise<Version> =>
  need(await api<Version>("/versions/draft/publish", { method: "POST", body: { note } }));
export const discardDraft = async (): Promise<void> => done(await api<null>("/versions/draft", { method: "DELETE" }));
export const restoreVersion = async (n: number, note: string): Promise<Version> =>
  need(await api<Version>(`/versions/${n}/restore`, { method: "POST", body: { note } }));

export const useRules = () => useQuery({ queryKey: RULES_KEY, queryFn: fetchRules });
export const useVersions = () => useQuery({ queryKey: VERSIONS_KEY, queryFn: fetchVersions });
export const useChanges = () => useQuery({ queryKey: CHANGES_KEY, queryFn: fetchChanges });

/** Zones of every camera (draft if there is one), for the zone dropdown. */
export function useAllZones(cameraIds: string[]) {
  return useQueries({
    queries: cameraIds.map((id) => ({
      queryKey: ["zones", id],
      queryFn: async (): Promise<ZoneList> => need(await api<ZoneList>(`/zones?camera_id=${id}`)),
    })),
    combine: (results) => {
      const seen = new Map<string, string>();
      for (const r of results) for (const z of r.data?.zones ?? []) seen.set(z.id, z.name);
      return [...seen].map(([id, name]) => ({ id, name }));
    },
  });
}

/** After any change to the draft, every list that shows it is fetched again. */
function useChanged<A, R>(fn: (arg: A) => Promise<R>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: async () => {
      await Promise.all([
        client.invalidateQueries({ queryKey: ["rules"] }),
        client.invalidateQueries({ queryKey: VERSIONS_KEY }),
        client.invalidateQueries({ queryKey: ["zones"] }),
      ]);
    },
  });
}

export const useSaveRule = () => useChanged((a: { id: string | null; body: RuleBody }) => saveRule(a.id, a.body));
export const useDeleteRule = () => useChanged(deleteRule);
export const usePublish = () => useChanged(publishDraft);
export const useDiscard = () => useChanged(discardDraft);
export const useRestore = () => useChanged((a: { number: number; note: string }) => restoreVersion(a.number, a.note));
