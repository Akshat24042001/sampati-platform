"use client";

import { Info } from "@/components/info";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { t } from "@/lib/i18n";
import { applyTemplate, COMPARES, problem, SEVERITIES, TEMPLATES, type Compare, type RuleForm, type Severity, type TemplateId } from "./sentence";

export interface ZoneChoice {
  id: string;
  name: string;
}

interface Props {
  form: RuleForm;
  zones: ZoneChoice[];
  saving: boolean;
  error: string | null;
  onChange: (form: RuleForm) => void;
  onSave: () => void;
  onDelete: () => void;
  onCancel: () => void;
}

const SELECT = "min-h-11 rounded-control border border-line bg-card px-2 text-sm font-semibold";
const NUMBER = "w-20 min-h-11 text-center font-semibold";

/** "When people in [zone] is [fewer than] [1] for [3] minutes, alert with [high]" as dropdowns. */
export function RuleBuilder({ form, zones, saving, error, onChange, onSave, onDelete, onCancel }: Props) {
  const set = (patch: Partial<RuleForm>): void => onChange({ ...form, ...patch });
  const zoneName = zones.find((z) => z.id === form.zoneId)?.name ?? "";
  const blocked = problem(form);
  return (
    <form
      className="flex flex-col gap-3 rounded-card border border-line bg-card p-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (blocked === null) onSave();
      }}
    >
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm text-soft">{t("rules.templates")}</span>
        {(Object.keys(TEMPLATES) as TemplateId[]).map((id) => (
          <Button key={id} type="button" onClick={() => onChange(applyTemplate(form, id, zoneName))}>
            {t(`rules.template.${id}`)}
          </Button>
        ))}
        <Info text={t("rules.templatesHelp")} />
      </div>
      <p className="flex flex-wrap items-center gap-2 text-base">
        <span>{t("rules.when")}</span>
        <select aria-label={t("rules.zone")} className={SELECT} value={form.zoneId} onChange={(e) => set({ zoneId: e.target.value })}>
          <option value="">{t("rules.pickZone")}</option>
          {zones.map((z) => (
            <option key={z.id} value={z.id}>{z.name}</option>
          ))}
        </select>
        <span>{t("rules.is")}</span>
        <select aria-label={t("rules.compareLabel")} className={SELECT} value={form.compare} onChange={(e) => set({ compare: e.target.value as Compare })}>
          {COMPARES.map((c) => (
            <option key={c} value={c}>{t(`rules.compare.${c}`)}</option>
          ))}
        </select>
        <Input aria-label={t("rules.valueLabel")} inputMode="numeric" className={NUMBER} value={form.value} onChange={(e) => set({ value: e.target.value })} />
        <span>{t("rules.peopleFor")}</span>
        <Input aria-label={t("rules.minutesLabel")} inputMode="decimal" className={NUMBER} value={form.minutes} onChange={(e) => set({ minutes: e.target.value })} />
        <span>{t("rules.minutesThen")}</span>
        <select aria-label={t("rules.severityLabel")} className={SELECT} value={form.severity} onChange={(e) => set({ severity: e.target.value as Severity })}>
          {SEVERITIES.map((s) => (
            <option key={s} value={s}>{t(`rules.severity.${s}`)}</option>
          ))}
        </select>
        <Info text={t("rules.sentenceHelp")} />
      </p>
      <Input aria-label={t("rules.name")} placeholder={t("rules.name")} value={form.name} onChange={(e) => set({ name: e.target.value })} />
      {blocked ? <p className="text-sm text-soft">{t(blocked)}</p> : null}
      {error ? <p role="alert" className="text-sm text-bad">{error}</p> : null}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" variant="primary" disabled={saving || blocked !== null}>{t("rules.save")}</Button>
        {form.id ? <Button type="button" onClick={onDelete}>{t("rules.delete")}</Button> : null}
        <Button type="button" onClick={onCancel}>{t("rules.cancel")}</Button>
      </div>
    </form>
  );
}
