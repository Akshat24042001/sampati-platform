import type { RuleBody } from "@/features/rules/sentence";
import type { components } from "@/lib/api-types";
import { t, tf } from "@/lib/i18n";
import type { Purpose } from "./editor";

export type Typical = components["schemas"]["TypicalOut"];

const SECOND = 1;
const MINUTE = 60 * SECOND;
const ZONE_MEASURE = "people_in_zone";

/** The alert each purpose starts with when "Also alert me" is ticked (D47). All can be changed on Rules. */
interface AlertDefault {
  compare: RuleBody["compare"];
  /** Null means the purpose's own number (staffed: fewer than N, capacity: more than N). */
  value: number | null;
  forSeconds: number;
  severity: RuleBody["severity"];
}
export const ALERT_DEFAULTS: Partial<Record<Purpose, AlertDefault>> = {
  restricted: { compare: "gt", value: 0, forSeconds: 5 * SECOND, severity: "high" },
  staffed: { compare: "lt", value: null, forSeconds: 5 * MINUTE, severity: "medium" },
  // "Standing" means someone is there this long; walking through is shorter.
  keep_clear: { compare: "gt", value: 0, forSeconds: 2 * MINUTE, severity: "medium" },
  no_lone: { compare: "eq", value: 1, forSeconds: 2 * MINUTE, severity: "high" },
  capacity: { compare: "gt", value: null, forSeconds: 1 * MINUTE, severity: "medium" },
};

/** Purposes that come with a starting alert. Watch and Ignore have none. */
export type AlertPurpose = Exclude<Purpose, "watch" | "ignore">;
export const canAlert = (purpose: Purpose): purpose is AlertPurpose => ALERT_DEFAULTS[purpose] !== undefined;

/** The rule to create with a new zone, or null when the purpose has no alert (watch, ignore). */
export function alertRule(purpose: Purpose, zoneId: string, zoneName: string, people: number): RuleBody | null {
  const d = ALERT_DEFAULTS[purpose];
  if (d === undefined) return null;
  return {
    name: tf("zones.alertName", { zone: zoneName, purpose: t(`zones.purpose.${purpose}.name`) }),
    measure: ZONE_MEASURE,
    zone_ids: [zoneId],
    compare: d.compare,
    value: d.value ?? people,
    for_seconds: d.forSeconds,
    severity: d.severity,
    permit: "any",
  };
}

/** "Restricted area 2 on Gate camera": the purpose plus the camera, numbered past names already used. */
export function suggestName(purpose: Purpose, camera: string, taken: string[]): string {
  const base = tf("zones.suggestName", { purpose: t(`zones.purpose.${purpose}.short`), camera });
  if (!taken.includes(base)) return base;
  let n = 2;
  while (taken.includes(`${base} ${n}`)) n += 1;
  return `${base} ${n}`;
}

/** The plain history line and the number to offer, or null when there is not enough data. */
export function typicalHint(purpose: Purpose, typical: Typical | undefined): { text: string; use: number | null } | null {
  if (typical === undefined) return null;
  if (!typical.enough || typical.max === null || typical.p50 === null || typical.p90 === null) {
    return { text: t("zones.typical.notEnough"), use: null };
  }
  const text = tf("zones.typical.usual", { low: typical.p50, high: typical.p90, max: typical.max, days: typical.days });
  if (purpose === "capacity") return { text, use: typical.max + 1 };
  if (purpose === "staffed") return { text, use: Math.max(1, typical.p50) };
  return { text, use: null };
}
