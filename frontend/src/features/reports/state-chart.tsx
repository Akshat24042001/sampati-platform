import { t, tf } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { partPercent, percent } from "./chart-math";
import { Legend } from "./day-chart";
import { STRIPES } from "./heatmap";
import { reportStateLabel } from "./labels";
import type { ReportState, ZoneStateTime } from "./types";

/** Order across the bar, and the same colours as the Today strip. */
export const STATE_ORDER: ReportState[] = ["covered", "short", "over_limit", "empty", "unknown", "off"];
const FILL: Record<ReportState, string> = {
  covered: "bg-ok",
  short: "bg-short",
  over_limit: "bg-bad",
  empty: "bg-badbg",
  unknown: "",
  off: "bg-line",
};
const styleOf = (s: ReportState) => (s === "unknown" ? { backgroundImage: STRIPES } : undefined);

export function stateShares(zone: ZoneStateTime): { state: ReportState; share: number }[] {
  const whole = zone.states.reduce((sum, s) => sum + s.seconds, 0);
  return STATE_ORDER.map((state) => ({ state, share: (zone.states.find((s) => s.state === state)?.seconds ?? 0) / (whole || 1) }))
    .filter((s) => s.share > 0);
}

/** One full-width bar per zone: how much of the time it was covered, short, too full, empty or unseen. */
export function StateChart({ zones }: { zones: ZoneStateTime[] }) {
  return (
    <div>
      <ul className="space-y-3">
        {zones.map((z) => {
          const parts = stateShares(z);
          const words = parts.map((p) => tf("reports.states.part", { state: reportStateLabel(p.state), percent: percent(p.share) ?? 0 })).join(", ");
          return (
            <li key={z.zone_key}>
              <div className="mb-1 truncate text-sm font-semibold">{z.name}</div>
              <div role="img" aria-label={`${z.name}: ${words}`} className="flex h-4 gap-[2px] overflow-hidden rounded-[4px]">
                {parts.map((p) => (
                  <i key={p.state} className={cn("block h-full", FILL[p.state])} style={{ width: `${partPercent(p.share, 1)}%`, ...styleOf(p.state) }} />
                ))}
              </div>
              <p className="mt-1 text-xs text-soft">{words}</p>
            </li>
          );
        })}
      </ul>
      <Legend items={STATE_ORDER.map((s) => ({ label: reportStateLabel(s), fill: FILL[s], style: styleOf(s) }))} />
      <p className="mt-1 text-xs text-soft">{t("reports.states.note")}</p>
    </div>
  );
}
