"use client";

import { useState } from "react";
import { Info } from "@/components/info";
import { Button } from "@/components/ui/button";
import { CheckChip } from "@/components/ui/checkbox";
import { Select } from "@/components/ui/select";
import { Input } from "@/components/ui/input";
import { t, tf } from "@/lib/i18n";
import { confirmAction } from "@/lib/notify";
import { limitDefaults, type LimitDefaults } from "./limits";
import { AdvancedPart } from "./rule-advanced";
import { TEMPLATE_ICONS } from "./rule-icon";
import { PermitPart, WhenPart } from "./rule-when";
import { applyTemplate, comparesFor, MEASURES, measureChange, PPE_MEASURE, problem, sentence, STILL_MEASURE, SEVERITIES, TEMPLATES, UNITS, type Compare, type RuleForm, type Severity, type TemplateId, type Unit, type ZoneMeasure } from "./sentence";
import { TEXT } from "@/features/provider/texts";
import { ANY_RULE, applyUseCase, changeZone, locksOf, mustPick, type RuleChoices } from "./use-case";
import { UseCasePicker } from "./use-case-picker";

export interface ZoneChoice {
  id: string;
  name: string;
  /** The camera that sees the zone, so two zones with one name can be told apart. */
  camera?: string;
}

interface Props {
  form: RuleForm;
  zones: ZoneChoice[];
  /** Safety kit items a rule may name (switched on only). */
  kitItems?: ZoneChoice[];
  /** Use cases this site has (D73). */
  choices?: RuleChoices;
  /** The rule as it was opened, when it is an existing one. */
  saved?: RuleForm | null;
  saving: boolean;
  /** Old unsaved changes are waiting, so saving is not possible yet. */
  blocked?: boolean;
  error: string | null;
  /** Site values that empty advanced boxes use. */
  defaults?: LimitDefaults;
  onChange: (form: RuleForm) => void;
  onSave: () => void;
  onDelete: () => void;
  onCancel: () => void;
}

const NUMBER = "w-20 min-h-11 text-center font-semibold";

/** "When [people in] [zone] is [fewer than] [1] for [3] minutes, alert with [high]" as dropdowns. */
export function RuleBuilder({ form, zones, kitItems = [], choices = ANY_RULE, saved = null, saving, blocked: waiting = false, error, defaults = limitDefaults(undefined), onChange, onSave, onDelete, onCancel }: Props) {
  const set = (patch: Partial<RuleForm>): void => onChange({ ...form, ...patch });
  const l = form.limits;
  const [picked, setPicked] = useState<TemplateId | null>(null);
  const advancedSet = l.cooldown !== "" || l.clearAfter !== "" || l.maxPerHour !== "" || l.still.preset !== "default" || form.window.on || form.permit !== "any";
  async function pickTemplate(id: TemplateId): Promise<void> {
    if (form.id !== null) {
      const yes = await confirmAction({ title: t("rules.templateSure"), body: t("rules.templateSureBody"), confirm: t("rules.templateConfirm"), danger: false });
      if (!yes) return;
    }
    setPicked(id);
    onChange(applyTemplate(form, id, zoneName));
  }
  const zoneName = zones.find((z) => z.id === form.zoneId)?.name ?? "";
  const blocked = problem(form);
  const kit = form.measure === PPE_MEASURE;
  const locks = locksOf(form, saved, choices);
  const picker = form.id === null && (choices.only_these || choices.use_cases.length > 0);
  const free = !choices.only_these && (form.id === null || form.useCase === null);
  return (
    <form
      className="flex flex-col gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (blocked === null && !saving && !waiting) onSave();
      }}
    >
      {picker ? <UseCasePicker uses={choices.use_cases} picked={form.useCase} onPick={(use) => { setPicked(null); onChange(applyUseCase(form, use, zoneName)); }} /> : null}
      {picker && free ? <p className="text-sm font-semibold">{TEXT.ownRule}</p> : null}
      {free ? <div className="flex flex-wrap items-center gap-2">
        <span className="flex items-center gap-2 text-sm text-soft">
          {t("rules.templates")} <Info text={t("rules.templatesHelp")} />
        </span>
        {(Object.keys(TEMPLATES) as TemplateId[]).map((id) => {
          const Icon = TEMPLATE_ICONS[id];
          return (
            <button
              key={id}
              type="button"
              title={t(`rules.templateLine.${id}`)}
              aria-pressed={picked === id}
              onClick={() => void pickTemplate(id)}
              className="inline-flex min-h-11 cursor-pointer items-center gap-2 rounded-full border border-line bg-card px-3.5 text-sm font-semibold hover:border-line-strong"
            >
              <Icon className="size-4 text-soft" aria-hidden />
              {t(`rules.template.${id}`)}
            </button>
          );
        })}
      </div> : null}
      {mustPick(form, choices) ? <Button type="button" className="self-start" onClick={onCancel}>{t("rules.cancel")}</Button> : <>
      {picked !== null ? <p className="text-sm text-soft">{t(`rules.templateLine.${picked}`)}</p> : null}
      <p className="flex flex-wrap items-center gap-2 text-base">
        <span>{t("rules.when")}</span>
        {locks.meaning ? <span>{t(`rules.measure.${form.measure}`)}</span> : (
          <Select aria-label={t("rules.measureLabel")} value={form.measure} onChange={(e) => set(measureChange(form, e.target.value as ZoneMeasure))}>
            {MEASURES.map((m) => (
              <option key={m} value={m}>{t(`rules.measure.${m}`)}</option>
            ))}
          </Select>
        )}
        <Select aria-label={t("rules.zone")} value={form.zoneId} onChange={(e) => set(changeZone(form, e.target.value, zones, choices))}>
          <option value="">{t("rules.pickZone")}</option>
          {zones.map((z) => (
            <option key={z.id} value={z.id}>{z.camera ? tf("rules.zoneOnCamera", { zone: z.name, camera: z.camera }) : z.name}</option>
          ))}
        </Select>
        {kit ? (
          <span>{t("rules.ppeMissing")}</span>
        ) : (
          <>
            <span>{t("rules.is")}</span>
            {locks.meaning ? <span>{t(`rules.compare.${form.compare}`)}</span> : (
              <Select aria-label={t("rules.compareLabel")} value={form.compare} onChange={(e) => set({ compare: e.target.value as Compare })}>
                {comparesFor(form.value).map((c) => (
                  <option key={c} value={c}>{t(`rules.compare.${c}`)}</option>
                ))}
              </Select>
            )}
            {locks.value ? <span className="font-semibold">{form.value}</span> : (
              <Input aria-label={t("rules.valueLabel")} inputMode="numeric" className={NUMBER} value={form.value} onChange={(e) => set({ value: e.target.value })} />
            )}
            <span>{t(`rules.countFor.${form.measure}`)}</span>
          </>
        )}
        <Input aria-label={t("rules.minutesLabel")} inputMode="decimal" className={NUMBER} value={form.duration} onChange={(e) => set({ duration: e.target.value })} />
        <Select aria-label={t("rules.unitLabel")} value={form.unit} onChange={(e) => set({ unit: e.target.value as Unit })}>
          {UNITS.map((u) => (
            <option key={u} value={u}>{t(`rules.unit.${u}`)}</option>
          ))}
        </Select>
        <span>{t("rules.then")}</span>
        <Select aria-label={t("rules.severityLabel")} value={form.severity} onChange={(e) => set({ severity: e.target.value as Severity })}>
          {SEVERITIES.map((s) => (
            <option key={s} value={s}>{t(`rules.severity.${s}`)}</option>
          ))}
        </Select>
        <Info text={t("rules.severityHelp")} />
        <Info text={t("rules.sentenceHelp")} />
      </p>
      {kit ? <p className="text-sm text-soft">{sentence(form, zoneName)}</p> : null}
      {kit ? (
        <KitPicker items={kitItems} picked={form.items} onChange={(items) => set({ items })} />
      ) : null}
      <Input aria-label={t("rules.name")} placeholder={t("rules.name")} value={form.name} onChange={(e) => set({ name: e.target.value })} />
      <AdvancedPart value={form.limits} defaults={defaults} isStill={form.measure === STILL_MEASURE} open={advancedSet} onChange={(limits) => set({ limits })}>
        <WhenPart value={form.window} onChange={(window) => set({ window })} />
        {form.zoneId !== "" ? <PermitPart value={form.permit} onChange={(permit) => set({ permit })} /> : null}
      </AdvancedPart>
      {blocked ? <p className="text-sm text-soft">{t(blocked)}</p> : null}
      {waiting ? <p className="text-sm text-short-text">{t("versions.pendingFirst")}</p> : null}
      {error ? <p role="alert" className="text-sm text-bad-text">{error}</p> : null}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" variant="primary" disabled={saving || waiting || blocked !== null} title={waiting ? t("versions.pendingFirst") : blocked ? t(blocked) : undefined}>{saving ? t("common.saving") : t("rules.save")}</Button>
        {form.id ? <Button type="button" disabled={saving || waiting} title={waiting ? t("versions.pendingFirst") : undefined} onClick={onDelete}>{t("rules.delete")}</Button> : null}
        <Button type="button" onClick={onCancel}>{t("rules.cancel")}</Button>
      </div>
      </>}
    </form>
  );
}

/** The safety kit items the rule asks for. A person missing any one of them counts. */
function KitPicker({ items, picked, onChange }: { items: ZoneChoice[]; picked: string[]; onChange: (ids: string[]) => void }) {
  const toggle = (id: string): void => onChange(picked.includes(id) ? picked.filter((p) => p !== id) : [...picked, id]);
  if (items.length === 0) return <p className="text-sm text-soft">{t("rules.noItems")}</p>;
  return (
    <fieldset className="flex flex-wrap items-center gap-2">
      <legend className="mb-1 flex items-center gap-2 text-sm text-soft">
        {t("rules.itemsLabel")} <Info text={t("rules.itemsHelp")} />
      </legend>
      {items.map((i) => (
        <CheckChip key={i.id} checked={picked.includes(i.id)} onChange={() => toggle(i.id)}>
          {i.name}
        </CheckChip>
      ))}
    </fieldset>
  );
}
