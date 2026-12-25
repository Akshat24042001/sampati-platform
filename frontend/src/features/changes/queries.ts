"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { components } from "@/lib/api-types";
import { apiQuery, type ChangeFilter } from "./logic";

export const AUDIT_PERMISSION = "audit.view";

export type EntryPage = components["schemas"]["Page_AuditEntryOut_"];

export function useChanges(filter: ChangeFilter, page: number) {
  return useQuery({
    queryKey: ["changes", filter, page],
    queryFn: async (): Promise<EntryPage> => {
      const result = await api<EntryPage>(`/logs/audit?${apiQuery(filter, page)}`);
      if (!result.ok) throw new Error(result.error);
      return result.data;
    },
    placeholderData: keepPreviousData,
  });
}
