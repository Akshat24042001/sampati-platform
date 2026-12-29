"use client";

import { useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import type { components } from "@/lib/api-types";
import { api, type ApiResult } from "@/lib/api";
import { ANY_RULE, type RuleChoices } from "./use-case";
import type { RuleBody, Rule, RulesReply } from "./sentence";
import { REFETCH_MS } from "@/features/today/queries";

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

export const switchRule = async (id: string, enabled: boolean): Promise<Rule> =>
  need(await api<Rule>(`/rules/${id}/enabled`, { method: "PUT", body: { enabled } }));

/** What each published rule is doing now. Asked again every few seconds, like the Today screen. */
export const useRuleStates = () =>
  useQuery({
    queryKey: ["rules", "states"],
    queryFn: async () => need(await api<components["schemas"]["RuleStateOut"][]>("/today/rules")),
    refetchInterval: REFETCH_MS,
  });

export const deleteRule = async (id: string): Promise<void> => done(await api<null>(`/rules/${id}`, { method: "DELETE" }));
export const publishDraft = async (note: string): Promise<Version> =>
  need(await api<Version>("/versions/draft/publish", { method: "POST", body: { note } }));
export const discardDraft = async (): Promise<void> => done(await api<null>("/versions/draft", { method: "DELETE" }));
export const restoreVersion = async (n: number, note: string): Promise<Version> =>
  need(await api<Version>(`/versions/${n}/restore`, { method: "POST", body: { note } }));

export const useRules = () => useQuery({ queryKey: RULES_KEY, queryFn: fetchRules });
/** The use cases this site has. Until the answer is there nothing is held back: the server decides anyway. */
export function useRuleChoices(enabled: boolean): RuleChoices {
  const found = useQuery({ queryKey: ["rules", "use-cases"], queryFn: async () => need(await api<RuleChoices>("/rules/use-cases")), enabled });
  return found.data ?? ANY_RULE;
}
export const useVersions = () => useQuery({ queryKey: VERSIONS_KEY, queryFn: fetchVersions });
export const useChanges = (enabled = true) => useQuery({ queryKey: CHANGES_KEY, queryFn: fetchChanges, enabled });

/** Zones of every camera (draft if there is one), for the zone dropdown. */
export function useAllZones(cameraIds: string[]) {
  return useZoneChoices(cameraIds.map((id) => ({ id, name: "" })));
}

/** Every zone once, with the name of the first camera that sees it ("Zone · Camera" in pickers). */
export function useZoneChoices(cameras: { id: string; name: string }[]) {
  return useQueries({
    queries: cameras.map((c) => ({
      queryKey: ["zones", c.id],
      queryFn: async (): Promise<ZoneList> => need(await api<ZoneList>(`/zones?camera_id=${c.id}`)),
    })),
    combine: (results) => zoneChoices(results.map((r, i) => ({ camera: cameras[i]?.name ?? "", cameraId: cameras[i]?.id ?? "", zones: r.data?.zones ?? [] }))),
  });
}

/** Each zone once, first camera wins; ignored areas (D47, D51) are not watched, so no rule can name them. */
export function zoneChoices(lists: { camera: string; cameraId?: string; zones: { id: string; name: string; ignored?: boolean }[] }[]): { id: string; name: string; camera: string; cameraId: string }[] {
  const seen = new Map<string, { id: string; name: string; camera: string; cameraId: string }>();
  for (const list of lists) {
    for (const z of list.zones) {
      if (z.ignored !== true && !seen.has(z.id)) seen.set(z.id, { id: z.id, name: z.name, camera: list.camera, cameraId: list.cameraId ?? "" });
    }
  }
  return [...seen.values()];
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

export const useRestore = () => useChanged((a: { number: number; note: string }) => restoreVersion(a.number, a.note));
