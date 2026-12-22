"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { apiQuery, type ReportFilter } from "./filters";
import type { Insights } from "./types";

export class ReportFailure extends Error {}

export async function fetchInsights(f: ReportFilter): Promise<Insights> {
  const result = await api<Insights>(`/insights?${apiQuery(f)}`);
  if (!result.ok) throw new ReportFailure(result.error);
  return result.data;
}

export function insightsOptions(f: ReportFilter) {
  return { queryKey: ["reports", f.from, f.to, f.zone, f.priority] as const, queryFn: () => fetchInsights(f) };
}

export function useInsights(f: ReportFilter) {
  return useQuery(insightsOptions(f));
}
