"use client";

import { useState, type CSSProperties } from "react";
import { t, tf } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { partPercent, ticks } from "./chart-math";
import { dayLabel, shortDay } from "./labels";
import type { DayCounts } from "./types";

export const SERIES = [
  { key: "high", label: "reports.priority.high", fill: "bg-bad" },
  { key: "medium", label: "reports.priority.medium", fill: "bg-short" },
  { key: "low", label: "reports.priority.low", fill: "bg-unknown" },
] as const;

const total = (d: DayCounts): number => d.high + d.medium + d.low;

export function Legend({ items }: { items: { label: string; fill: string; style?: CSSProperties }[] }) {
  return (
    <ul className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-soft">
      {items.map((i) => (
        <li key={i.label} className="inline-flex items-center gap-1.5">
          <span aria-hidden className={cn("size-2.5 rounded-sm", i.fill)} style={i.style} />
          {i.label}
        </li>
      ))}
    </ul>
  );
}

function dayText(d: DayCounts): string {
  return tf("reports.perDay.tip", { day: dayLabel(d.day), high: d.high, medium: d.medium, low: d.low });
}

/** Alerts per day as stacked columns by priority. Pointing at a day shows its numbers, clicking it opens that day. */
export function DayChart({ days, onPickDay }: { days: DayCounts[]; onPickDay: (day: string) => void }) {
  const [active, setActive] = useState<number | null>(null);
  const axis = ticks(Math.max(0, ...days.map(total)));
  const top = axis[axis.length - 1] ?? 1;
  const tip = active === null ? null : days[active];
  const left = active !== null && active < days.length / 2;
  const first = days[0];
  const mid = days.length > 2 ? days[Math.floor(days.length / 2)] : undefined;
  const last = days.length > 1 ? days[days.length - 1] : undefined;
  return (
    <div>
      <div className="flex gap-2">
        <div aria-hidden className="relative h-44 w-7 shrink-0 text-right font-mono text-[11px] text-soft">
          {axis.map((v) => <span key={v} className="absolute right-0 -translate-y-1/2" style={{ bottom: `${partPercent(v, top)}%` }}>{v}</span>)}
        </div>
        <div className="relative h-44 min-w-0 flex-1">
          {axis.map((v) => <i key={v} aria-hidden className="absolute inset-x-0 border-t border-dashed border-line" style={{ bottom: `${partPercent(v, top)}%` }} />)}
          <div className="relative flex h-full items-stretch" onMouseLeave={() => setActive(null)}>
            {days.map((d, i) => {
              const parts = SERIES.filter((s) => d[s.key] > 0);
              return (
                <button
                  key={d.day}
                  type="button"
                  aria-label={dayText(d)}
                  onMouseEnter={() => setActive(i)}
                  onFocus={() => setActive(i)}
                  onBlur={() => setActive(null)}
                  onClick={() => onPickDay(d.day)}
                  className="group flex min-w-0 flex-1 flex-col justify-end px-[12%] focus-visible:outline-offset-0"
                >
                  <span className="flex flex-col gap-[2px]" style={{ height: `${partPercent(total(d), top)}%` }}>
                    {parts.map((s, j) => (
                      <i key={s.key} className={cn("block min-h-[2px] w-full group-hover:opacity-80", s.fill, j === 0 && "rounded-t-[4px]")} style={{ flexGrow: d[s.key] }} />
                    ))}
                  </span>
                </button>
              );
            })}
          </div>
          {tip && (
            <div role="tooltip" className={cn("pointer-events-none absolute top-0 z-10 rounded-control bg-ink px-2.5 py-1.5 text-xs text-white shadow-lg", left ? "left-0" : "right-0")}>
              <b className="block">{dayLabel(tip.day)}</b>
              {SERIES.map((s) => <span key={s.key} className="block">{t(s.label)}: {tip[s.key]}</span>)}
            </div>
          )}
        </div>
      </div>
      {first && (
        <div aria-hidden className="ml-9 mt-1 flex justify-between text-[11px] text-soft">
          <span>{shortDay(first.day)}</span>
          {mid && <span>{shortDay(mid.day)}</span>}
          {last && <span>{shortDay(last.day)}</span>}
        </div>
      )}
      <Legend items={SERIES.map((s) => ({ label: t(s.label), fill: s.fill }))} />
      <p className="mt-1 text-xs text-soft">{t("reports.perDay.hint")}</p>
    </div>
  );
}
