"use client";

import { useEffect, useRef, type KeyboardEvent } from "react";
import { Bell, Camera, Cpu, Hourglass, Languages, Lock, ShieldCheck, Users, type LucideIcon } from "lucide-react";
import { t, type TextKey } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { type TabId } from "./logic";

export const TAB_ICON: Record<TabId, LucideIcon> = {
  general: Languages,
  cameras: Camera,
  counting: Users,
  still: Hourglass,
  alerts: Bell,
  ppe: ShieldCheck,
  privacy: Lock,
  system: Cpu,
};
export const PANEL_ID = "settings-panel";
const STEP: Record<string, number> = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 };

export const tabName = (tab: TabId): string => t(`settings.sections.${tab}` as TextKey);

/** The groups of settings: a list on the left on a wide screen, a row that scrolls on a phone. */
export function SettingsTabs({ tabs, active, onPick }: { tabs: TabId[]; active: TabId | null; onPick: (tab: TabId) => void }) {
  const list = useRef<HTMLDivElement>(null);
  // On a phone the row scrolls, so bring the open tab into view.
  useEffect(() => {
    list.current?.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: "nearest", inline: "center" });
  }, [active]);
  const move = (event: KeyboardEvent, index: number) => {
    const step = STEP[event.key];
    const next = step ? tabs[(index + step + tabs.length) % tabs.length] : undefined;
    if (!next) return;
    event.preventDefault();
    onPick(next);
    list.current?.querySelector<HTMLButtonElement>(`#tab-${next}`)?.focus();
  };
  return (
    <div ref={list} role="tablist" aria-label={t("settings.groups")} className="-mx-4 flex gap-1.5 overflow-x-auto px-4 pb-1 [scrollbar-width:none] lg:mx-0 lg:w-56 lg:shrink-0 lg:flex-col lg:overflow-visible lg:px-0">
      {tabs.map((tab, index) => {
        const Icon = TAB_ICON[tab];
        const on = tab === active;
        return (
          <button
            key={tab}
            id={`tab-${tab}`}
            type="button"
            role="tab"
            aria-selected={on}
            aria-controls={PANEL_ID}
            tabIndex={on || (active === null && index === 0) ? 0 : -1}
            onClick={() => onPick(tab)}
            onKeyDown={(event) => move(event, index)}
            className={cn(
              "flex min-h-11 shrink-0 cursor-pointer items-center gap-2 rounded-control border px-3 text-left text-sm font-medium",
              on ? "border-line-strong bg-card text-ink shadow-card" : "border-transparent text-soft hover:bg-card hover:text-ink",
            )}
          >
            <Icon className="size-4 shrink-0" aria-hidden />
            {tabName(tab)}
          </button>
        );
      })}
    </div>
  );
}
