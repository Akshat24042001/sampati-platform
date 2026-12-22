"use client";

import { useRef } from "react";
import { t } from "@/lib/i18n";
import type { ZoneState } from "@/features/today/types";
import { ZoneLabels, ZoneOverlay } from "./zone-overlay";
import { useMse, type TileStatus } from "./use-mse";

const NOTE: Record<Exclude<TileStatus, "playing">, "live.connecting" | "live.lost" | "live.needsH264"> = {
  connecting: "live.connecting",
  lost: "live.lost",
  needsH264: "live.needsH264",
};

export function VideoTile({ id, name, zones }: { id: string; name: string; zones: ZoneState[] }) {
  const video = useRef<HTMLVideoElement>(null);
  const status = useMse(id, video);
  return (
    <figure className="relative aspect-video overflow-hidden rounded-card bg-tile">
      <video ref={video} muted playsInline className="h-full w-full object-contain" />
      <ZoneOverlay zones={zones} />
      <ZoneLabels zones={zones} />
      <figcaption className="absolute left-1 top-1 max-w-[calc(100%-0.5rem)] truncate whitespace-nowrap rounded-card bg-tile/60 px-1.5 py-0.5 text-xs text-white">
        {name}
      </figcaption>
      {status !== "playing" && (
        <p role="status" className="absolute inset-x-2 top-8 rounded-card bg-tile/70 p-2 text-sm text-white">
          {t(NOTE[status])}
        </p>
      )}
    </figure>
  );
}
