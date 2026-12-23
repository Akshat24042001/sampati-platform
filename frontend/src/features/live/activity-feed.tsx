"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { t, tf } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { clockOn, explain, hasLimits, zoneStateLabel } from "@/features/today/format";
import type { Incident, ZoneState } from "@/features/today/types";
import { addLines, incidentEntries, peopleText, ruleSeconds, secondsLeft, zoneLines, type FeedEntry, type FeedLine, type Rule } from "./feed";

const TICK_MS = 1000;
const MAX_ALERTS = 20;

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

const DOT: Record<ZoneState["state"], string> = {
  covered: "bg-ok", short: "bg-short", empty: "bg-bad", over_limit: "bg-bad", unknown: "bg-unknown", off: "bg-unknown",
};

function zoneDot(z: ZoneState): string {
  // A zone with no rule limits (D51) is never good or bad by its count.
  if (!hasLimits(z) && z.state !== "unknown" && z.state !== "off") return "bg-forest";
  if (z.max_people === 0) return z.state === "covered" ? "bg-ok" : z.state === "over_limit" ? "bg-bad" : DOT[z.state];
  return DOT[z.state];
}

const CARD = "rounded-card border border-line bg-card shadow-card";
const HEAD = "flex items-center justify-between gap-2 border-b border-line px-3.5 py-2.5";
const TITLE = "text-[14px] font-semibold";

/** One row per zone: people, state, since when, and the alert countdown when a rule is waiting. */
export function NowCards({ zones, rules, incidents = [] }: { zones: ZoneState[]; rules: Rule[]; incidents?: Incident[] }) {
  const now = useNow();
  return (
    <section aria-label={t("live.nowTitle")} className={CARD}>
      <h2 className={cn(HEAD, TITLE)}>{t("live.nowTitle")}</h2>
      <ul className="divide-y divide-line">
        {zones.map((z) => {
          const alert = incidents.find((i) => i.subject_id === z.zone_key && (i.status === "open" || i.status === "acknowledged"));
          const seconds = alert ? null : ruleSeconds(rules, z);
          const left = seconds === null ? null : secondsLeft(seconds, z.since, now);
          return (
            <li key={z.zone_key} className="flex items-start gap-2.5 px-3.5 py-2.5">
              <span aria-hidden className={cn("mt-1.5 size-2.5 shrink-0 rounded-full", zoneDot(z))} />
              <div className="min-w-0">
                <b className="block text-[14px]">{z.name}</b>
                <span className="block text-sm text-soft">
                  {[z.state === "unknown" || !hasLimits(z) ? null : peopleText(z.count), zoneStateLabel(z)].filter(Boolean).join(", ")}
                  {z.since && ` ${tf("live.since", { time: clockOn(z.since) })}`}
                </span>
                {alert && (
                  <span role="alert" className="block text-sm font-semibold text-bad">
                    {tf("live.alertOpen", { time: clockOn(alert.opened_at) })}
                  </span>
                )}
                {left !== null && (
                  <span role="timer" className="block text-sm font-semibold text-short-text">
                    {left > 0 ? tf("live.alertCountdown", { seconds: left }) : t("live.alertDue")}
                  </span>
                )}
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

const SEVERITY: Record<string, string> = { high: "bg-bad", medium: "bg-short", low: "bg-unknown" };

/** Open alerts, newest first, each a link to Incidents. Empty means all is well. */
export function AlertsCard({ incidents = [], zones }: { incidents?: Incident[]; zones: ZoneState[] }) {
  const open = incidents.filter((i) => i.status === "open");
  return (
    <section aria-label={t("live.alertsTitle")} className={CARD}>
      <div className={HEAD}>
        <h2 className={TITLE}>{t("live.alertsTitle")}</h2>
        <span className={cn("rounded-full px-2 py-0.5 text-xs font-semibold", open.length ? "bg-badbg text-bad-text" : "bg-okbg text-ok-text")}>
          {open.length ? tf("live.alertsOpen", { count: open.length }) : t("live.alertsNone")}
        </span>
      </div>
      {open.length > 0 && (
        <ul className="max-h-64 divide-y divide-line overflow-y-auto">
          {open.slice(0, MAX_ALERTS).map((i) => {
            const text = explain(i, zones);
            return (
              <li key={i.id}>
                <Link href="/incidents/" className="flex items-start gap-2.5 px-3.5 py-2.5 hover:bg-paper">
                  <span aria-hidden className={cn("mt-1.5 size-2.5 shrink-0 rounded-full", SEVERITY[i.severity] ?? "bg-unknown")} />
                  <span className="min-w-0">
                    <b className="block text-[14px]">{text.title}</b>
                    <span className="block text-sm text-soft">{clockOn(i.opened_at)}{text.detail && ` · ${text.detail}`}</span>
                  </span>
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

export function ActivityFeed({ lines, zones, rules, incidents }: { lines: FeedLine[]; zones: ZoneState[]; rules: Rule[]; incidents?: Incident[] }) {
  return (
    <aside aria-label={t("live.feedTitle")} className="flex flex-col gap-3">
      <AlertsCard incidents={incidents} zones={zones} />
      <NowCards zones={zones} rules={rules} incidents={incidents} />
      <section className={CARD}>
        <h2 className={cn(HEAD, TITLE)}>{t("live.feedTitle")}</h2>
        {lines.length === 0 ? (
          <p className="px-3.5 py-3 text-sm text-soft">{t("live.feedEmpty")}</p>
        ) : (
          <ul className="flex max-h-[40vh] flex-col gap-1.5 overflow-y-auto px-3.5 py-3 text-sm">
            {lines.map((line) => (
              <li key={line.id}>{line.text}</li>
            ))}
          </ul>
        )}
      </section>
    </aside>
  );
}
