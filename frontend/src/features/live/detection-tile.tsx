"use client";

import { useRef } from "react";
import { t, tf } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { hasLimits, zoneStateLabel } from "@/features/today/format";
import type { ZoneState } from "@/features/today/types";
import type { DetectionState } from "./layout";
import { useFrame, useOnScreen } from "./use-frame";

const CHIP: Record<ZoneState["state"], string> = {
  covered: "bg-ok",
  short: "bg-short",
  empty: "bg-bad",
  over_limit: "bg-bad",
  unknown: "bg-unknown",
  off: "bg-unknown",
};

/** Colour of a zone chip on a tile. A restricted zone with nobody inside is fine (green). */
export function chipColour(zone: Pick<ZoneState, "state" | "min_people" | "max_people">): string {
  if (!hasLimits(zone) && zone.state !== "unknown" && zone.state !== "off") return "bg-forest";
  if (zone.max_people === 0 && zone.state === "covered") return CHIP.covered;
  return CHIP[zone.state];
}

/** Zone states written on the picture, so a problem is visible without reading the side panel. */
export function ZoneChips({ zones }: { zones: ZoneState[] }) {
  if (zones.length === 0) return null;
  return (
    <ul className="absolute inset-x-1.5 bottom-1.5 flex flex-wrap gap-1">
      {zones.map((z) => (
        <li key={z.zone_key} className="flex items-center gap-1.5 rounded-full bg-black/65 px-2 py-0.5 text-xs font-medium text-white backdrop-blur-sm">
          <span aria-hidden className={cn("size-2 rounded-full", chipColour(z))} />
          {z.name}: {zoneStateLabel(z)}
        </li>
      ))}
    </ul>
  );
}

export function DetectionTileView({
  name,
  state,
  src,
  age,
  zones = [],
}: {
  name: string;
  state: DetectionState;
  src: string | null;
  age: number | null;
  zones?: ZoneState[];
}) {
  return (
    <figure className={"relative aspect-video overflow-hidden rounded-card bg-tile"}>
      {state === "showing" && src && (
        // A live picture that updates by itself; there is nothing to optimise here.
        // eslint-disable-next-line @next/next/no-img-element
        <img src={src} alt={tf("live.detectionAlt", { name })} className="h-full w-full object-contain" />
      )}
      {state === "checking" && (
        <p role="status" className="absolute inset-0 flex items-center justify-center text-sm text-white/80">{t("live.connecting")}</p>
      )}
      {state === "cantSee" && (
        <p role="status" className="absolute inset-0 flex items-center justify-center p-3 text-center text-sm text-white">
          {t("live.detectionStale")}
        </p>
      )}
      <figcaption className="absolute left-1.5 top-1.5 flex max-w-[calc(100%-0.75rem)] items-center gap-1.5 truncate whitespace-nowrap rounded-full bg-black/65 px-2.5 py-0.5 text-xs font-medium text-white backdrop-blur-sm">
        <span aria-hidden className={cn("size-2 shrink-0 rounded-full", state === "showing" ? "bg-ok" : "bg-unknown")} />
        {name}
        {state === "showing" && age !== null && <span className="text-white/70">{tf("live.checkedAgo", { seconds: Math.round(age) })}</span>}
      </figcaption>
      {state === "showing" && <ZoneChips zones={zones} />}
    </figure>
  );
}

/** One camera's checked picture with boxes burnt in. It loads only while on screen. */
export function DetectionTile({ id, name, zones = [] }: { id: string; name: string; zones?: ZoneState[] }) {
  const ref = useRef<HTMLDivElement>(null);
  const active = useOnScreen(ref);
  const frame = useFrame(id, active);
  return (
    <div ref={ref}>
      <DetectionTileView name={name} state={frame.state} src={frame.src} age={frame.age} zones={zones} />
    </div>
  );
}
