"use client";

import { Info } from "@/components/info";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { t } from "@/lib/i18n";
import { canSave, type ItemForm } from "./form";
import { BODY_AREAS, type BodyArea } from "./queries";

interface Props {
  form: ItemForm;
  saving: boolean;
  error: string | null;
  onChange: (form: ItemForm) => void;
  onSave: () => void;
  onCancel: () => void;
}

const SELECT = "min-h-11 rounded-control border border-line bg-card px-2 text-sm font-semibold";

/** Add or change one item: name, words for the model, where on the body. */
export function ItemEditor({ form, saving, error, onChange, onSave, onCancel }: Props) {
  const set = (patch: Partial<ItemForm>): void => onChange({ ...form, ...patch });
  return (
    <form
      className="flex flex-col gap-3 rounded-card border border-line bg-card p-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (canSave(form)) onSave();
      }}
    >
      <label className="flex flex-col gap-1 text-sm">
        {t("ppe.name")}
        <Input value={form.name} maxLength={100} onChange={(e) => set({ name: e.target.value })} />
      </label>
      <label className="flex flex-col gap-1 text-sm">
        <span className="flex items-center gap-2">
          {t("ppe.words")} <Info text={t("ppe.wordsHelp")} />
        </span>
        <Input value={form.words} maxLength={500} placeholder="helmet. hard hat." onChange={(e) => set({ words: e.target.value })} />
      </label>
      <label className="flex flex-col gap-1 text-sm">
        <span className="flex items-center gap-2">
          {t("ppe.area")} <Info text={t("ppe.areaHelp")} />
        </span>
        <select className={SELECT} value={form.area} onChange={(e) => set({ area: e.target.value as BodyArea })}>
          {BODY_AREAS.map((a) => (
            <option key={a} value={a}>{t(`ppe.areas.${a}`)}</option>
          ))}
        </select>
      </label>
      {error ? <p role="alert" className="text-sm text-bad">{error}</p> : null}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" variant="primary" disabled={saving || !canSave(form)}>{t("ppe.save")}</Button>
        <Button type="button" onClick={onCancel}>{t("ppe.cancel")}</Button>
      </div>
    </form>
  );
}
