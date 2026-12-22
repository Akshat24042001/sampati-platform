import type { Incident } from "@/features/today/types";
import { MARKS, type Mark } from "./queries";

export interface Available {
  acknowledge: boolean;
  resolve: boolean;
  marks: readonly Mark[];
}

export const ACT_PERMISSION = "incidents.act";

/** Which buttons to show. Nothing at all without the permission. */
export function available(incident: Incident, canAct: boolean): Available {
  if (!canAct) return { acknowledge: false, resolve: false, marks: [] };
  return {
    acknowledge: incident.status === "open",
    resolve: incident.status !== "resolved",
    marks: MARKS,
  };
}

export function pagesFor(total: number, size: number): number {
  return Math.max(1, Math.ceil(total / size));
}
