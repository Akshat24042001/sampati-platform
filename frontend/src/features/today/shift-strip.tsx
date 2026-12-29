"use client";

import { Loading } from "@/components/ui/loading";
import { useState, type PointerEvent } from "react";
import { Button } from "@/components/ui/button";
import { Empty, Section } from "@/components/ui/section";
import { cn } from "@/lib/utils";
import { t, tf } from "@/lib/i18n";
import { clock, clockOn, clockSeconds, hasLimits, howLong, plainStateLabel, segments, stateLabel, zoneStateLabel, type Segment } from "./format";
import { StateTag } from "./state-tag";
import type { StateName, ZoneState, ZoneStates } from "./types";

const PERCENT = 100;

interface Props {
  status: "loading" | "error" | "ready";
  data: ZoneStates | undefined;
  onRetry: () => void;
}

const FILL: Record<StateName, string> = {
  covered: "bg-ok",
  short: "bg-short",
  empty: "bg-bad",
  over_limit: "bg-bad",
  unknown: "",
  off: "",
};

/** A zone with no limits (D51) is never good or bad: someone there is one calm colour, nobody is blank. */
const PLAIN_FILL: Record<StateName, string> = {
  covered: "bg-forest/60",
  short: "bg-forest/60",
  empty: "",
  over_limit: "bg-forest/60",
  unknown: "",
  off: "",
};

/** Grey stripes for Can't see, so it never looks like a calm green or an empty red. */
const STRIPES = "repeating-linear-gradient(45deg, var(--color-unknown) 0 4px, var(--color-card) 4px 8px)";

/** The piece under a point given as a share of the bar's width (0 to 100). */
function pieceAt(parts: Segment[], percent: number): Segment | undefined {
  let edge = 0;
  for (const p of parts) {
    edge += p.widthPercent;
    if (percent <= edge) return p;
  }
  return parts.at(-1);
}

function Bar({ zone, data }: { zone: ZoneState; data: ZoneStates }) {
  const parts = segments(zone.periods, data.day_start, data.now);
  const since = zone.since ? clockOn(zone.since) : t("today.strip.noData");
  const [point, setPoint] = useState<number | null>(null);
  const restricted = zone.max_people === 0;
  const plain = !hasLimits(zone);
  const fill = plain ? PLAIN_FILL : FILL;

  // Mouse hover, or a tap on a phone, shows the state there with its exact start, end and length.
  const show = (e: PointerEvent<HTMLDivElement>): void => {
    const box = e.currentTarget.getBoundingClientRect();
    if (box.width <= 0) return;
    setPoint(Math.min(PERCENT, Math.max(0, ((e.clientX - box.left) / box.width) * PERCENT)));
  };
  const piece = point === null ? undefined : pieceAt(parts, point);
  const readout = piece
    ? tf("today.strip.at", {
        state: plain ? plainStateLabel(piece.state) : stateLabel(piece.state, restricted),
        from: clockSeconds(Date.parse(piece.from)),
        to: clockSeconds(Date.parse(piece.to)),
        length: howLong(Date.parse(piece.to) - Date.parse(piece.from)),
      })
    : "";

  return (
    <div className="relative">
      <div
        role="img"
        aria-label={tf("today.strip.label", { zone: zone.name, state: zoneStateLabel(zone), time: since })}
        className="flex h-[22px] cursor-crosshair touch-pan-y overflow-hidden rounded-control border border-line bg-card"
        onPointerMove={show}
        onPointerDown={show}
        onPointerLeave={(e) => { if (e.pointerType === "mouse") setPoint(null); }}
      >
        {parts.map((p) => (
          <i
            key={p.from + p.state}
            className={cn("block h-full", fill[p.state])}
            style={{ width: `${p.widthPercent}%`, ...(p.state === "unknown" ? { backgroundImage: STRIPES } : {}) }}
          />
        ))}
      </div>
      {point !== null && piece && (
        <>
          <span aria-hidden className="pointer-events-none absolute top-0 h-[22px] w-px bg-ink" style={{ left: `${point}%` }} />
          <span
            role="status"
            className="pointer-events-none absolute bottom-full z-10 mb-1.5 whitespace-nowrap rounded-control bg-ink px-2 py-1 font-mono text-xs text-card shadow"
            style={{ left: `${point}%`, transform: `translateX(-${point}%)` }}
          >
            {readout}
          </span>
        </>
      )}
    </div>
  );
}

export function ShiftStrip({ status, data, onRetry }: Props) {
  let body;
  if (status === "loading") {
    body = <Loading label={t("today.strip.loading")} className="justify-center" />;
  } else if (status === "error" || !data) {
    body = (
      <div role="alert">
        <p className="mb-2 text-bad-text">{t("today.strip.error")}</p>
        <Button onClick={onRetry}>{t("today.problems.retry")}</Button>
      </div>
    );
  } else if (data.zones.length === 0) {
    body = (
      <Empty title={t("today.strip.emptyTitle")} sub={t("today.strip.emptyNext")} />
    );
  } else {
    body = (
      <div>
        <div className="hidden grid-cols-[150px_1fr_92px] gap-3 pb-1 font-mono sm:grid text-sm text-soft">
          <span />
          <span className="flex justify-between"><span>{clock(data.day_start)}</span><span>{t("today.strip.now")}</span></span>
          <span />
        </div>
        {data.zones.map((zone) => (
          <div key={zone.zone_key} className="grid grid-cols-[1fr_auto] items-center gap-x-3 gap-y-1 py-1.5 sm:grid-cols-[150px_1fr_92px]">
            <strong className="truncate">{zone.name}</strong>
            <div className="order-last col-span-2 sm:order-none sm:col-span-1"><Bar zone={zone} data={data} /></div>
            <StateTag state={zone.state} restricted={zone.max_people === 0} label={hasLimits(zone) && !zone.reconnecting ? undefined : zoneStateLabel(zone)} />
          </div>
        ))}
      </div>
    );
  }
  return <Section title={t("today.strip.title")}>{body}</Section>;
}
