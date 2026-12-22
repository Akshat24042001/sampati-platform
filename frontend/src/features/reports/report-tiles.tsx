import type { ReactNode } from "react";
import { ArrowDown, ArrowUp, BellRing, CheckCheck, Minus, Siren, Timer } from "lucide-react";
import { IconBox } from "@/components/ui/section";
import { t, tf } from "@/lib/i18n";
import { change, percent } from "./chart-math";
import { minutesText } from "./labels";
import type { Totals } from "./types";

function Tile({ icon, label, value, sub }: { icon: ReactNode; label: string; value: string; sub: ReactNode }) {
  return (
    <li className="flex flex-col items-start gap-2 rounded-card border border-line bg-card p-3 shadow-card sm:flex-row sm:items-center sm:gap-3 sm:p-4">
      <IconBox>{icon}</IconBox>
      <div className="min-w-0">
        <div className="truncate text-sm text-soft">{label}</div>
        <div className="font-mono text-xl font-semibold leading-tight">{value}</div>
        <div className="text-xs text-soft">{sub}</div>
      </div>
    </li>
  );
}

/** "3 more than the 7 days before", with an arrow. Words carry the meaning, not colour. */
export function Change({ now, before, days }: { now: number; before: number; days: number }) {
  const c = change(now, before);
  const Icon = c.direction === "up" ? ArrowUp : c.direction === "down" ? ArrowDown : Minus;
  const text = c.direction === "same" ? tf("reports.tiles.same", { days }) : tf(c.direction === "up" ? "reports.tiles.more" : "reports.tiles.fewer", { count: c.by, days });
  return (
    <span className="inline-flex items-center gap-1 text-ink">
      <Icon aria-hidden className="size-3.5 shrink-0" />
      {text}
    </span>
  );
}

export function ReportTiles({ totals, previous, days }: { totals: Totals | undefined; previous: Totals | undefined; days: number }) {
  const dash = "-";
  const ack = percent(totals?.acknowledged_share);
  return (
    <ul className="mb-4 grid grid-cols-2 gap-2.5 sm:gap-3 xl:grid-cols-4">
      <Tile
        icon={<BellRing className="size-5" aria-hidden />}
        label={t("reports.tiles.alerts")}
        value={totals ? String(totals.alerts) : dash}
        sub={totals && previous ? <Change now={totals.alerts} before={previous.alerts} days={days} /> : dash}
      />
      <Tile
        icon={<Siren className="size-5" aria-hidden />}
        label={t("reports.tiles.high")}
        value={totals ? String(totals.high) : dash}
        sub={totals && previous ? <Change now={totals.high} before={previous.high} days={days} /> : dash}
      />
      <Tile
        icon={<CheckCheck className="size-5" aria-hidden />}
        label={t("reports.tiles.acknowledged")}
        value={ack === null ? dash : `${ack}%`}
        sub={t("reports.tiles.acknowledgedSub")}
      />
      <Tile
        icon={<Timer className="size-5" aria-hidden />}
        label={t("reports.tiles.median")}
        value={totals ? minutesText(totals.median_minutes_to_acknowledge) : dash}
        sub={t("reports.tiles.medianSub")}
      />
    </ul>
  );
}
