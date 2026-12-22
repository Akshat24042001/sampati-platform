"use client";

import type { ReactNode } from "react";
import { Info } from "@/components/info";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { t, tf } from "@/lib/i18n";
import { STILL_PRESETS, type LimitDefaults, type LimitsForm, type StillForm, type StillPreset } from "./limits";

const NUMBER = "w-24 min-h-11 text-center font-semibold";

function Field({ label, help, children }: { label: string; help: string; children: ReactNode }) {
  return (
    <div className="flex flex-wrap items-center gap-2 text-base">
      <span className="flex min-w-36 items-center gap-2 text-sm text-soft">
        {label} <Info text={help} />
      </span>
      {children}
    </div>
  );
}

/** "How still counts" for a not moving rule: camera setting, three presets, or two own numbers (D46). */
function StillPart({ value, onChange }: { value: StillForm; onChange: (v: StillForm) => void }) {
  const set = (patch: Partial<StillForm>): void => onChange({ ...value, ...patch });
  return (
    <div className="flex flex-col gap-2">
      <Field label={t("rules.still.label")} help={t("rules.still.help")}>
        <Select aria-label={t("rules.still.label")} value={value.preset} onChange={(e) => set({ preset: e.target.value as StillPreset })}>
          {STILL_PRESETS.map((p) => (
            <option key={p} value={p}>{t(`rules.still.preset.${p}`)}</option>
          ))}
        </Select>
        {value.preset !== "custom" ? <span className="text-sm text-soft">{t(`rules.still.presetHelp.${value.preset}`)}</span> : null}
      </Field>
      {value.preset === "custom" ? (
        <div className="flex flex-col gap-2 rounded-control border border-line p-2">
          <Field label={t("rules.still.window")} help={t("rules.still.windowHelp")}>
            <Input aria-label={t("rules.still.window")} inputMode="numeric" className={NUMBER} value={value.window} onChange={(e) => set({ window: e.target.value })} />
          </Field>
          <Field label={t("rules.still.limit")} help={t("rules.still.limitHelp")}>
            <Input aria-label={t("rules.still.limit")} inputMode="decimal" className={NUMBER} value={value.limit} onChange={(e) => set({ limit: e.target.value })} />
          </Field>
        </div>
      ) : null}
    </div>
  );
}

/** The optional part of a rule, closed at first. Empty boxes show the site value in grey (D45). */
export function AdvancedPart({ value, defaults, isStill, open, onChange, children }: {
  value: LimitsForm;
  defaults: LimitDefaults;
  isStill: boolean;
  /** Open at first when something in it is already set. */
  open: boolean;
  onChange: (v: LimitsForm) => void;
  children?: ReactNode;
}) {
  const set = (patch: Partial<LimitsForm>): void => onChange({ ...value, ...patch });
  return (
    <details open={open} className="group rounded-control border border-line">
      <summary className="flex min-h-11 cursor-pointer items-center gap-2 px-3 text-sm font-semibold">
        {t("rules.advanced")} <Info text={t("rules.advancedHelp")} />
      </summary>
      <div className="flex flex-col gap-3 border-t border-line p-3">
        <Field label={t("rules.cooldownLabel")} help={t("rules.cooldownHelp")}>
          <Input aria-label={t("rules.cooldownLabel")} inputMode="decimal" className={NUMBER} value={value.cooldown}
            placeholder={tf("rules.defaultValue", { n: defaults.cooldownMinutes })} onChange={(e) => set({ cooldown: e.target.value })} />
          <span>{t("rules.minutesUnit")}</span>
        </Field>
        <Field label={t("rules.clearAfterLabel")} help={t("rules.clearAfterHelp")}>
          <Input aria-label={t("rules.clearAfterLabel")} inputMode="numeric" className={NUMBER} value={value.clearAfter}
            placeholder={tf("rules.defaultValue", { n: defaults.clearAfterSeconds })} onChange={(e) => set({ clearAfter: e.target.value })} />
          <span>{t("rules.secondsUnit")}</span>
        </Field>
        <Field label={t("rules.maxPerHourLabel")} help={t("rules.maxPerHourHelp")}>
          <Input aria-label={t("rules.maxPerHourLabel")} inputMode="numeric" className={NUMBER} value={value.maxPerHour}
            placeholder={t("rules.noLimitPlaceholder")} onChange={(e) => set({ maxPerHour: e.target.value })} />
          <span>{t("rules.maxPerHourUnit")}</span>
        </Field>
        {isStill ? <StillPart value={value.still} onChange={(still) => set({ still })} /> : null}
        {children}
      </div>
    </details>
  );
}
