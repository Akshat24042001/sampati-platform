"use client";

import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { t, tf } from "@/lib/i18n";
import { clock, stateLabel } from "@/features/today/format";
import type { Incident, ZoneState } from "@/features/today/types";
import { addLines, incidentEntries, peopleText, ruleSeconds, secondsLeft, zoneLines, type FeedEntry, type FeedLine, type Rule } from "./feed";

const TICK_MS = 1000;

async function fetchRules(): Promise<Rule[]> {
  const result = await api<Rule[]>("/rules");
  if (!result.ok) throw new Error(result.error);
  return result.data;
}

/** The published rules. They change rarely, so they are fetched once a minute at most. */
export function useRulesQuery() {
  return useQuery({ queryKey: ["rules"], queryFn: fetchRules, staleTime: 60_000 });
}

export function useRules(): Rule[] {
  return useRulesQuery().data ?? [];
}

/** Builds the feed from changes in zone states and new incidents. Nothing is invented between updates. */
export function useActivityFeed(
  zones: ZoneState[] | undefined,
  incidents: Incident[] | undefined,
  rules: Rule[],
): FeedLine[] {
  const [lines, setLines] = useState<FeedLine[]>([]);
  const prevZones = useRef<ZoneState[] | undefined>(undefined);
  const known = useRef<Set<string> | null>(null);
  const nextId = useRef(0);

  useEffect(() => {
    if (!zones) return;
    const now = new Date();
    const entries: FeedEntry[] = zoneLines(prevZones.current, zones, rules, now).map((text) => ({ text, at: now.getTime() }));
    prevZones.current = zones;
    if (incidents) {
      // Every alert not seen yet becomes a line at its real time; addLines puts all lines in time order.
      const seen = known.current ?? new Set<string>();
      entries.push(...incidentEntries(seen, incidents, rules, zones));
      known.current = new Set(incidents.map((i) => i.id));
    }
    if (entries.length === 0) return;
    setLines((old) => addLines(old, entries, nextId.current));
    nextId.current += entries.length;
  }, [zones, incidents, rules]);

  return lines;
}

function useNow(): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), TICK_MS);
    return () => window.clearInterval(timer);
  }, []);
  return now;
}

/** One card per zone: people, state, since when, and the alert countdown when a rule is waiting. */
export function NowCards({ zones, rules, incidents = [] }: { zones: ZoneState[]; rules: Rule[]; incidents?: Incident[] }) {
  const now = useNow();
  return (
    <section aria-label={t("live.nowTitle")} className="flex flex-col gap-2">
      <h2 className="text-[15px] font-semibold">{t("live.nowTitle")}</h2>
      {zones.map((z) => {
        const alert = incidents.find((i) => i.subject_id === z.zone_key && (i.status === "open" || i.status === "acknowledged"));
        const seconds = alert ? null : ruleSeconds(rules, z);
        const left = seconds === null ? null : secondsLeft(seconds, z.since, now);
        return (
          <div key={z.zone_key} className="rounded-card border border-line bg-card p-3">
            <b className="block text-[15px]">{z.name}</b>
            <span className="block text-[13px]">
              {[z.state === "unknown" ? null : peopleText(z.count), stateLabel(z.state)].filter(Boolean).join(", ")}
              {z.since && ` ${tf("live.since", { time: clock(z.since) })}`}
            </span>
            {alert && (
              <span role="alert" className="block text-[13px] font-semibold text-bad">
                {tf("live.alertOpen", { time: clock(alert.opened_at) })}
              </span>
            )}
            {left !== null && (
              <span role="timer" className="block text-[13px] font-semibold">
                {left > 0 ? tf("live.alertCountdown", { seconds: left }) : t("live.alertDue")}
              </span>
            )}
          </div>
        );
      })}
    </section>
  );
}

export function ActivityFeed({ lines, zones, rules, incidents }: { lines: FeedLine[]; zones: ZoneState[]; rules: Rule[]; incidents?: Incident[] }) {
  return (
    <aside aria-label={t("live.feedTitle")} className="flex flex-col gap-3">
      <NowCards zones={zones} rules={rules} incidents={incidents} />
      <div className="rounded-card border border-line bg-card p-3.5">
        <h2 className="mb-2 text-[15px] font-semibold">{t("live.feedTitle")}</h2>
        {lines.length === 0 ? (
          <p className="text-[13px] text-soft">{t("live.feedEmpty")}</p>
        ) : (
          <ul className="flex max-h-[50vh] flex-col gap-1.5 overflow-y-auto text-[13px]">
            {lines.map((line) => (
              <li key={line.id}>{line.text}</li>
            ))}
          </ul>
        )}
      </div>
    </aside>
  );
}
