"use client";

import { useState } from "react";
import { t, tf } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { heatLevel, oneDecimal } from "./chart-math";
import { heatText } from "./labels";
import type { BusyZone } from "./types";

const HEAT_FILL = ["bg-heat-1", "bg-heat-2", "bg-heat-3", "bg-heat-4", "bg-heat-5"] as const;
/** Grey stripes for Can't see, the same as the Today strip. */
export const STRIPES = "repeating-linear-gradient(45deg, var(--color-unknown) 0 3px, var(--color-card) 3px 6px)";
const HOURS_PER_DAY = 24;
const HOURS = Array.from({ length: HOURS_PER_DAY }, (_, h) => h);
const LABEL_EVERY = 3;

function fill(value: number | null, max: number): string {
  const level = heatLevel(value, max);
  return level === null ? "" : (HEAT_FILL[level - 1] ?? HEAT_FILL[0]);
}

/** Zones down, hours across, darker means more people on average. Scrolls sideways on a phone. */
export function Heatmap({ zones }: { zones: BusyZone[] }) {
  const [readout, setReadout] = useState<string | null>(null);
  const max = Math.max(0, ...zones.flatMap((z) => z.hours.map((v) => v ?? 0)));
  return (
    <div>
      <div className="overflow-x-auto">
        <table className="min-w-[640px] border-separate border-spacing-[2px] text-xs" onMouseLeave={() => setReadout(null)}>
          <thead>
            <tr>
              <th scope="col" className="sr-only">{t("reports.busy.zone")}</th>
              {HOURS.map((h) => (
                <th key={h} scope="col" className="w-6 text-center font-mono font-normal text-soft">{h % LABEL_EVERY === 0 ? String(h).padStart(2, "0") : ""}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {zones.map((z) => (
              <tr key={z.zone_key}>
                <th scope="row" className="sticky left-0 z-[1] max-w-32 truncate bg-card pr-2 text-left font-semibold">{z.name}</th>
                {z.hours.map((v, h) => {
                  const text = heatText(z.name, h, v);
                  return (
                    <td key={h} className="p-0">
                      <button
                        type="button"
                        aria-label={text}
                        onMouseEnter={() => setReadout(text)}
                        onFocus={() => setReadout(text)}
                        className={cn("block h-7 w-full min-w-6 rounded-[3px]", fill(v, max))}
                        style={v === null ? { backgroundImage: STRIPES } : undefined}
                      />
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p aria-live="polite" className="mt-2 min-h-5 text-sm text-ink">{readout ?? t("reports.busy.hint")}</p>
      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-soft">
        <span className="inline-flex items-center gap-1.5">
          {t("reports.busy.fewer")}
          {HEAT_FILL.map((f) => <span key={f} aria-hidden className={cn("size-2.5 rounded-sm", f)} />)}
          {tf("reports.busy.more", { people: oneDecimal(max) })}
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span aria-hidden className="size-2.5 rounded-sm" style={{ backgroundImage: STRIPES }} />
          {t("today.state.unknown")}
        </span>
      </div>
    </div>
  );
}
