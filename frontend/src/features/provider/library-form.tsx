"use client";

import { useState, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { CheckChip, Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { PermitPart, WhenPart } from "@/features/rules/rule-when";
import { comparesFor, MEASURES, measureChange, PPE_MEASURE, sentence, SEVERITIES, UNITS, type Compare, type Severity, type Unit, type ZoneMeasure } from "@/features/rules/sentence";
import { t } from "@/lib/i18n";
import { libraryProblem, type LibForm } from "./library-logic";
import { TEXT } from "./texts";

interface Props {
  form: LibForm;
  packs: string[];
  saving: boolean;
  error: string | null;
  onChange: (form: LibForm) => void;
  onSave: () => void;
  onCancel: () => void;
}

const Field = ({ label, children }: { label: string; children: ReactNode }) => (
  <label className="flex flex-col gap-1 text-sm font-semibold">{label}{children}</label>
);

export function LibraryForm({ form, packs, saving, error, onChange, onSave, onCancel }: Props) {
  const set = (patch: Partial<LibForm>): void => onChange({ ...form, ...patch });
  const blocked = libraryProblem(form);
  return (
    <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (blocked === null && !saving) onSave(); }}>
      <Field label={TEXT.useName}><Input value={form.name} maxLength={100} onChange={(e) => set({ name: e.target.value })} /></Field>
      <Field label={TEXT.useHelp}><Input value={form.help} maxLength={300} onChange={(e) => set({ help: e.target.value })} /></Field>
      <Meaning form={form} set={set} />
      <div className="flex flex-wrap items-end gap-3">
        <Field label={TEXT.lasts}><Input className="w-24" inputMode="decimal" value={form.duration} onChange={(e) => set({ duration: e.target.value })} /></Field>
        <Select aria-label={t("rules.unitLabel")} value={form.unit} onChange={(e) => set({ unit: e.target.value as Unit })}>
          {UNITS.map((u) => <option key={u} value={u}>{t(`rules.unit.${u}`)}</option>)}
        </Select>
        <Select aria-label={t("rules.severityLabel")} value={form.severity} onChange={(e) => set({ severity: e.target.value as Severity })}>
          {SEVERITIES.map((s) => <option key={s} value={s}>{t(`rules.severity.${s}`)}</option>)}
        </Select>
      </div>
      <WhenPart value={form.window} onChange={(window) => set({ window })} />
      <PermitPart value={form.permit} onChange={(permit) => set({ permit })} />
      <PackPicker all={packs} picked={form.packs} onChange={(next) => set({ packs: next })} />
      <Field label={TEXT.price}><Input className="w-40" inputMode="numeric" value={form.price} onChange={(e) => set({ price: e.target.value })} /></Field>
      <p className="-mt-3 text-sm text-soft">{TEXT.priceHelp}</p>
      {form.id ? <Checkbox checked={form.retired} onChange={(retired) => set({ retired })}>{TEXT.retire}<span className="block text-sm text-soft">{TEXT.retireHelp}</span></Checkbox> : null}
      {blocked ? <p className="text-sm text-soft">{blocked}</p> : null}
      {error ? <p role="alert" className="text-sm text-bad-text">{error}</p> : null}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" variant="primary" disabled={blocked !== null || saving}>{saving ? TEXT.saving : TEXT.saveUse}</Button>
        <Button type="button" onClick={onCancel}>{t("common.cancel")}</Button>
      </div>
    </form>
  );
}

/** What it watches for. Fixed once saved: sold use cases must keep meaning what was sold. */
function Meaning({ form, set }: { form: LibForm; set: (patch: Partial<LibForm>) => void }) {
  if (form.id !== null) {
    return (
      <div className="rounded-control border border-line bg-paper px-3 py-2 text-sm">
        <p className="font-semibold">{sentence(form, "")}</p>
        <p className="text-soft">{TEXT.meaningFixed}{form.valueOpen ? ` ${TEXT.valueOpen}.` : ""}</p>
      </div>
    );
  }
  const kit = form.measure === PPE_MEASURE;
  return (
    <fieldset className="flex flex-col gap-2">
      <legend className="mb-1 text-sm font-semibold">{TEXT.meaning}</legend>
      <div className="flex flex-wrap items-center gap-2">
        <Select aria-label={t("rules.measureLabel")} value={form.measure} onChange={(e) => set(measureChange(form, e.target.value as ZoneMeasure))}>
          {MEASURES.map((m) => <option key={m} value={m}>{t(`rules.measure.${m}`)}</option>)}
        </Select>
        {kit ? null : (
          <>
            <span>{t("rules.is")}</span>
            <Select aria-label={t("rules.compareLabel")} value={form.compare} onChange={(e) => set({ compare: e.target.value as Compare })}>
              {comparesFor(form.value).map((c) => <option key={c} value={c}>{t(`rules.compare.${c}`)}</option>)}
            </Select>
            <Input aria-label={t("rules.valueLabel")} inputMode="numeric" className="w-20 text-center" value={form.value} onChange={(e) => set({ value: e.target.value })} />
          </>
        )}
      </div>
      {kit ? null : <Checkbox checked={form.valueOpen} onChange={(valueOpen) => set({ valueOpen })}>{TEXT.valueOpen}</Checkbox>}
    </fieldset>
  );
}

function PackPicker({ all, picked, onChange }: { all: string[]; picked: string[]; onChange: (packs: string[]) => void }) {
  const [own, setOwn] = useState("");
  const shown = [...new Set([...all, ...picked])];
  function add(): void {
    const name = own.trim();
    if (name !== "" && !picked.includes(name)) onChange([...picked, name]);
    setOwn("");
  }
  return (
    <fieldset className="flex flex-wrap items-center gap-2">
      <legend className="mb-1 text-sm font-semibold">{TEXT.packs}</legend>
      {shown.map((p) => (
        <CheckChip key={p} checked={picked.includes(p)} onChange={(on) => onChange(on ? [...picked, p] : picked.filter((x) => x !== p))}>{p}</CheckChip>
      ))}
      <Input className="w-44" aria-label={TEXT.newPack} placeholder={TEXT.newPack} maxLength={40} value={own} onChange={(e) => setOwn(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); add(); } }} />
      <Button type="button" onClick={add} disabled={own.trim() === ""}>{TEXT.addPack}</Button>
    </fieldset>
  );
}
