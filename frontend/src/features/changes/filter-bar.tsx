"use client";

import { useState } from "react";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { isDay, matchPreset, PRESETS, presetRange, type PresetId } from "@/features/reports/filters";
import { t, type TextKey } from "@/lib/i18n";
import { TYPES, typeLabel, type ChangeFilter } from "./logic";

export interface PersonOption {
  id: string;
  username: string;
}

const LABEL = "flex min-w-0 flex-col gap-1 text-sm font-semibold";

/** One row of filters above the list: person, type and dates. */
export function FilterBar({ filter, people, onChange }: { filter: ChangeFilter; people: PersonOption[]; onChange: (f: ChangeFilter) => void }) {
  const today = new Date();
  const [customOpen, setCustomOpen] = useState(false);
  const preset: PresetId = customOpen ? "custom" : matchPreset(filter.from, filter.to, today);

  function pickPreset(id: PresetId): void {
    setCustomOpen(id === "custom");
    if (id !== "custom") onChange({ ...filter, ...presetRange(id, today) });
  }

  function pickDay(which: "from" | "to", value: string): void {
    if (!isDay(value)) return;
    const next = { ...filter, [which]: value };
    if (next.from > next.to) next[which === "from" ? "to" : "from"] = value;
    onChange(next);
  }

  return (
    <div className="mb-4 flex flex-wrap items-end gap-3 rounded-card border border-line bg-card p-3 shadow-card">
      <label className={LABEL}>
        {t("changes.person")}
        <Select compact value={filter.person} onChange={(e) => onChange({ ...filter, person: e.target.value })} className="w-44">
          <option value="">{t("changes.everyone")}</option>
          {people.map((p) => <option key={p.id} value={p.id}>{p.username}</option>)}
        </Select>
      </label>
      <label className={LABEL}>
        {t("changes.typeFilter")}
        <Select compact value={filter.type} onChange={(e) => onChange({ ...filter, type: e.target.value })} className="w-48 max-w-full">
          <option value="">{t("changes.allTypes")}</option>
          {TYPES.map((type) => <option key={type} value={type}>{typeLabel(type)}</option>)}
        </Select>
      </label>
      <label className={LABEL}>
        {t("reports.filter.period")}
        <Select compact value={preset} onChange={(e) => pickPreset(e.target.value as PresetId)} className="w-44">
          {PRESETS.map((p) => <option key={p} value={p}>{t(`reports.preset.${p}` as TextKey)}</option>)}
        </Select>
      </label>
      {preset === "custom" && (
        <div className="flex flex-wrap gap-3">
          <label className={LABEL}>
            {t("reports.filter.from")}
            <Input type="date" value={filter.from} max={filter.to} onChange={(e) => pickDay("from", e.target.value)} className="min-h-9 w-40 py-1 text-sm" />
          </label>
          <label className={LABEL}>
            {t("reports.filter.to")}
            <Input type="date" value={filter.to} min={filter.from} onChange={(e) => pickDay("to", e.target.value)} className="min-h-9 w-40 py-1 text-sm" />
          </label>
        </div>
      )}
    </div>
  );
}
