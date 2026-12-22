import type { components } from "@/lib/api-types";

export type Insights = components["schemas"]["InsightsOut"];
export type Totals = components["schemas"]["TotalsOut"];
export type DayCounts = components["schemas"]["DayOut"];
export type KindCount = components["schemas"]["KindOut"];
export type AlertKind = KindCount["kind"];
export type ZoneAlerts = components["schemas"]["ZoneAlertsOut"];
export type BusyZone = components["schemas"]["BusyZoneOut"];
export type ZoneStateTime = components["schemas"]["ZoneStateTimeOut"];
export type ReportState = components["schemas"]["StateSecondsOut"]["state"];
export type CameraUptime = components["schemas"]["CameraUptimeOut"];
