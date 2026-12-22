"use client";

import { Info } from "@/components/info";
import { Segmented } from "@/components/ui/segmented";
import { cn } from "@/lib/utils";
import { t } from "@/lib/i18n";
import { crossesMidnight, DAYS, dayName, PERMITS, QUICK_DAYS, toggleDay, type Permit, type QuickDays, type WindowForm } from "./window";

const TIME = "min-h-11 rounded-control border border-line bg-card px-3 py-2 text-base text-ink";
const CHIP = "inline-flex min-h-9 cursor-pointer items-center rounded-full border px-3 text-sm font-semibold";

/** "Always" or "Only at certain times": day chips, quick picks and start and end times (D42). */
export function WhenPart({ value, onChange }: { value: WindowForm; onChange: (w: WindowForm) => void }) {
  const set = (patch: Partial<WindowForm>): void => onChange({ ...value, ...patch });
  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2">
        <span className="flex items-center gap-2 text-sm text-soft">
          {t("rules.window.label")} <Info text={t("rules.window.help")} />
        </span>
        <Segmented
          label={t("rules.window.label")}
          value={value.on ? "some" : "always"}
          options={[
            { value: "always", label: t("rules.window.always") },
            { value: "some", label: t("rules.window.some") },
          ]}
          onChange={(v) => set({ on: v === "some" })}
        />
      </div>
      {value.on ? (
        <div className="flex flex-col gap-2 rounded-control border border-line p-2">
          <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label={t("rules.window.days")}>
            {DAYS.map((d) => (
              <button
                key={d}
                type="button"
                aria-pressed={value.days.includes(d)}
                onClick={() => set({ days: toggleDay(value.days, d) })}
                className={cn(CHIP, value.days.includes(d) ? "border-forest bg-forest text-white" : "border-line bg-card text-soft hover:text-ink")}
              >
                {dayName(d)}
              </button>
            ))}
            <span className="mx-1 text-line-strong" aria-hidden>|</span>
            {(Object.keys(QUICK_DAYS) as QuickDays[]).map((q) => (
              <button key={q} type="button" onClick={() => set({ days: [...QUICK_DAYS[q]] })} className={cn(CHIP, "border-line bg-card hover:border-line-strong")}>
                {t(`rules.window.quick.${q}`)}
              </button>
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-2 text-base">
            <span>{t("rules.window.from")}</span>
            <input type="time" aria-label={t("rules.window.start")} className={TIME} value={value.start} onChange={(e) => set({ start: e.target.value })} />
            <span>{t("rules.window.to")}</span>
            <input type="time" aria-label={t("rules.window.end")} className={TIME} value={value.end} onChange={(e) => set({ end: e.target.value })} />
            {crossesMidnight(value) ? <span className="text-sm font-semibold text-short-text">{t("rules.window.nextDay")}</span> : null}
          </div>
        </div>
      ) : null}
    </div>
  );
}

/** Whether the rule depends on a permit to work on its zone (D43). */
export function PermitPart({ value, onChange }: { value: Permit; onChange: (p: Permit) => void }) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="flex items-center gap-2 text-sm text-soft">
        {t("rules.permit.label")} <Info text={t("rules.permit.help")} />
      </span>
      <Segmented label={t("rules.permit.label")} value={value} options={PERMITS.map((p) => ({ value: p, label: t(`rules.permit.option.${p}`) }))} onChange={onChange} />
    </div>
  );
}
