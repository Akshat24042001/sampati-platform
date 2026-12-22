"use client";

import { useState } from "react";
import { Input } from "@/components/ui/input";
import { Segmented } from "@/components/ui/segmented";
import { Select } from "@/components/ui/select";
import { t, type TextKey } from "@/lib/i18n";
import { isDay, matchPreset, PRESETS, presetRange, PRIORITIES, type PresetId, type Priority, type ReportFilter } from "./filters";

interface ZoneOption {
  zone_key: string;
  name: string;
}

/** One row of filters above the whole report: dates, zone and priority. */
export function FilterBar({ filter, zones, onChange }: { filter: ReportFilter; zones: ZoneOption[]; onChange: (f: ReportFilter) => void }) {
  const today = new Date();
  const matched = matchPreset(filter.from, filter.to, today);
  const [customOpen, setCustomOpen] = useState(false);
  const preset: PresetId = customOpen ? "custom" : matched;

  function pickPreset(id: PresetId): void {
    if (id === "custom") {
      setCustomOpen(true);
      return;
    }
    setCustomOpen(false);
    onChange({ ...filter, ...presetRange(id, today) });
  }

  function pickDay(which: "from" | "to", value: string): void {
    if (!isDay(value)) return;
    const next = { ...filter, [which]: value };
    if (next.from > next.to) next[which === "from" ? "to" : "from"] = value;
    onChange(next);
  }

  return (
    <div className="mb-4 flex flex-wrap items-end gap-3 rounded-card border border-line bg-card p-3 shadow-card">
      <label className="flex min-w-0 flex-col gap-1 text-sm font-semibold">
        {t("reports.filter.period")}
        <Select compact value={preset} onChange={(e) => pickPreset(e.target.value as PresetId)} className="w-44">
          {PRESETS.map((p) => <option key={p} value={p}>{t(`reports.preset.${p}` as TextKey)}</option>)}
        </Select>
      </label>
      {preset === "custom" && (
        <div className="flex flex-wrap gap-3">
          <label className="flex flex-col gap-1 text-sm font-semibold">
            {t("reports.filter.from")}
            <Input type="date" value={filter.from} max={filter.to} onChange={(e) => pickDay("from", e.target.value)} className="min-h-9 w-40 py-1 text-sm" />
          </label>
          <label className="flex flex-col gap-1 text-sm font-semibold">
            {t("reports.filter.to")}
            <Input type="date" value={filter.to} min={filter.from} onChange={(e) => pickDay("to", e.target.value)} className="min-h-9 w-40 py-1 text-sm" />
          </label>
        </div>
      )}
      <label className="flex min-w-0 flex-col gap-1 text-sm font-semibold">
        {t("reports.filter.zone")}
        <Select compact value={filter.zone ?? ""} onChange={(e) => onChange({ ...filter, zone: e.target.value || null })} className="w-48 max-w-full">
          <option value="">{t("reports.filter.allZones")}</option>
          {zones.map((z) => <option key={z.zone_key} value={z.zone_key}>{z.name}</option>)}
        </Select>
      </label>
      <div className="flex min-w-0 flex-col gap-1 text-sm font-semibold">
        <span>{t("reports.filter.priority")}</span>
        <Segmented<Priority>
          label={t("reports.filter.priority")}
          value={filter.priority}
          onChange={(priority) => onChange({ ...filter, priority })}
          options={PRIORITIES.map((p) => ({ value: p, label: t(`reports.priority.${p}` as TextKey) }))}
        />
      </div>
    </div>
  );
}
