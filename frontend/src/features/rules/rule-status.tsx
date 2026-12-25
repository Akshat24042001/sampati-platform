import type { components } from "@/lib/api-types";
import { Badge } from "@/components/ui/section";
import { t, tf, type TextKey } from "@/lib/i18n";

export type RuleState = components["schemas"]["RuleStateOut"]["state"];
export type Show = "all" | "on" | "off";

const TONES = {
  watching: "ok",
  alerting: "bad",
  cannot_see: "warn",
  outside_hours: "muted",
  permit_open: "muted",
  no_permit: "muted",
  off: "muted",
} as const satisfies Record<RuleState, "ok" | "bad" | "warn" | "muted">;

/** What the rule is doing right now, as a word with a colour. */
export function StatusBadge({ state }: { state: RuleState }) {
  return (
    <Badge tone={TONES[state]} dot>
      {t(`rules.state.${state}` as TextKey)}
    </Badge>
  );
}

export const isOn = (rule: { enabled?: boolean }): boolean => rule.enabled ?? true;

export function shown<T extends { enabled?: boolean }>(rules: T[], show: Show): T[] {
  return show === "all" ? rules : rules.filter((r) => isOn(r) === (show === "on"));
}

const SUMMARY: [TextKey, RuleState[]][] = [
  ["rules.summary.alerting", ["alerting"]],
  ["rules.summary.watching", ["watching"]],
  ["rules.summary.cannotSee", ["cannot_see"]],
  ["rules.summary.paused", ["outside_hours", "permit_open", "no_permit"]],
  ["rules.summary.off", ["off"]],
];

/** "1 with an alert, 3 watching now, 1 off". Groups with no rules are left out. */
export function summaryText(states: RuleState[]): string {
  return SUMMARY.map(([key, group]) => ({ key, n: states.filter((s) => group.includes(s)).length }))
    .filter((g) => g.n > 0)
    .map((g) => tf(g.key, { n: g.n }))
    .join(", ");
}
