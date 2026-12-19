import type { components } from "@/lib/api-types";

export type Incident = components["schemas"]["IncidentOut"];
export type ZoneStates = components["schemas"]["ZoneStatesOut"];
export type ZoneState = components["schemas"]["ZoneStateOut"];
export type StatePeriod = components["schemas"]["StatePeriodOut"];
export type StateName = ZoneState["state"];
