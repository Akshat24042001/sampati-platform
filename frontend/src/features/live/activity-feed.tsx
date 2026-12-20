"use client";

import { useEffect, useRef, useState } from "react";
import { t } from "@/lib/i18n";
import type { Incident, ZoneState } from "@/features/today/types";
import { addLines, incidentLines, zoneLines, type FeedLine } from "./feed";

/** Builds the feed from changes in zone states and new incidents. Nothing is invented between updates. */
export function useActivityFeed(zones: ZoneState[] | undefined, incidents: Incident[] | undefined): FeedLine[] {
  const [lines, setLines] = useState<FeedLine[]>([]);
  const prevZones = useRef<ZoneState[] | undefined>(undefined);
  const known = useRef<Set<string> | null>(null);
  const nextId = useRef(0);

  useEffect(() => {
    if (!zones) return;
    const texts = zoneLines(prevZones.current, zones, new Date());
    prevZones.current = zones;
    if (incidents) {
      if (known.current !== null) texts.push(...incidentLines(known.current, incidents, zones));
      known.current = new Set(incidents.map((i) => i.id));
    }
    if (texts.length === 0) return;
    setLines((old) => addLines(old, texts, nextId.current));
    nextId.current += texts.length;
  }, [zones, incidents]);

  return lines;
}

export function ActivityFeed({ lines }: { lines: FeedLine[] }) {
  return (
    <aside aria-label={t("live.feedTitle")} className="rounded-card border border-line bg-card p-3.5">
      <h2 className="mb-2 text-[15px] font-semibold">{t("live.feedTitle")}</h2>
      {lines.length === 0 ? (
        <p className="text-[13px] text-soft">{t("live.feedEmpty")}</p>
      ) : (
        <ul className="flex max-h-[70vh] flex-col gap-1.5 overflow-y-auto text-[13px]">
          {lines.map((line) => (
            <li key={line.id}>{line.text}</li>
          ))}
        </ul>
      )}
    </aside>
  );
}
