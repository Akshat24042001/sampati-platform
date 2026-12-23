"use client";

import Link from "next/link";
import { BellRing, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { t } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { clockOn, explain } from "@/features/today/format";
import { useProblems, useZoneStates } from "@/features/today/queries";
import type { Incident } from "@/features/today/types";

/** How long a new-alert card stays on screen. */
export const TOAST_MS = 12_000;
const MAX_TOASTS = 3;
const CHECK_MS = 1000;
const BEEP_HZ = 880;
const BEEP_SECONDS = 0.18;
const BEEP_GAIN = 0.08;

/** Alerts not seen before. The first load only remembers what is already open, so old alerts do not pop up. */
export function newAlerts(seen: Set<string> | null, incidents: Incident[]): Incident[] {
  if (seen === null) return [];
  return incidents.filter((i) => i.status === "open" && !seen.has(i.id));
}

function beep(): void {
  try {
    const ctx = new AudioContext();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.frequency.value = BEEP_HZ;
    gain.gain.value = BEEP_GAIN;
    osc.connect(gain).connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + BEEP_SECONDS);
    osc.onended = () => void ctx.close();
  } catch {
    // Sound is a bonus; the card on screen is the alert.
  }
}

/** Number of open alerts, for the badge on the menu. */
export function useOpenCount(): number {
  const problems = useProblems();
  return (problems.data ?? []).filter((i) => i.status === "open").length;
}

/** Cards in the corner for alerts that open while the screen is up, on every screen. */
export function AlertToasts() {
  const problems = useProblems();
  const zones = useZoneStates();
  const seen = useRef<Set<string> | null>(null);
  const [toasts, setToasts] = useState<{ incident: Incident; until: number }[]>([]);

  useEffect(() => {
    if (!problems.data) return;
    const fresh = newAlerts(seen.current, problems.data);
    seen.current = new Set([...(seen.current ?? []), ...problems.data.map((i) => i.id)]);
    if (fresh.length === 0) return;
    if (fresh.some((i) => i.severity === "high")) beep();
    const until = Date.now() + TOAST_MS;
    setToasts((old) => [...fresh.map((incident) => ({ incident, until })), ...old].slice(0, MAX_TOASTS));
  }, [problems.data]);

  useEffect(() => {
    if (toasts.length === 0) return;
    const timer = window.setInterval(() => setToasts((old) => old.filter((x) => x.until > Date.now())), CHECK_MS);
    return () => window.clearInterval(timer);
  }, [toasts.length]);

  if (toasts.length === 0) return null;
  const zoneList = zones.data?.zones ?? [];
  return (
    <div aria-live="assertive" className="pointer-events-none fixed inset-x-3 top-3 z-[60] flex flex-col items-stretch gap-2 md:left-auto md:right-5 md:top-5 md:w-96">
      {toasts.map(({ incident: i }) => {
        const text = explain(i, zoneList);
        return (
          <div
            key={i.id}
            role="alert"
            className={cn(
              "pointer-events-auto flex items-start gap-3 rounded-card border-l-4 bg-nav p-3.5 text-white shadow-lg",
              i.severity === "high" ? "border-bad" : "border-short",
            )}
          >
            <BellRing aria-hidden className={cn("mt-0.5 size-5 shrink-0", i.severity === "high" ? "text-bad" : "text-short")} />
            <Link href={`/incidents/?id=${i.id}`} className="min-h-11 min-w-0 flex-1" onClick={() => setToasts((old) => old.filter((x) => x.incident.id !== i.id))}>
              <b className="block text-[15px]">{text.title}</b>
              <span className="block text-sm text-nav-text">{clockOn(i.opened_at)} · {t("alerts.open")}</span>
            </Link>
            <button type="button" aria-label={t("alerts.dismiss")} onClick={() => setToasts((old) => old.filter((x) => x.incident.id !== i.id))} className="-m-2 flex size-11 shrink-0 items-center justify-center text-nav-text hover:text-white">
              <X aria-hidden className="size-4" />
            </button>
          </div>
        );
      })}
    </div>
  );
}
