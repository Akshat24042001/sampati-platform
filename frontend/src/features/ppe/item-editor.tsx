"use client";

import { Info } from "@/components/info";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import { Sheet } from "@/components/ui/sheet";
import { Input } from "@/components/ui/input";
import { t } from "@/lib/i18n";
import { canSave, type ItemForm } from "./form";
import { BODY_AREAS, type BodyArea } from "./queries";

interface Props {
  form: ItemForm;
  saving: boolean;
  error: string | null;
  dirty?: boolean;
  onChange: (form: ItemForm) => void;
  onSave: () => void;
  onCancel: () => void;
}


const FORM_ID = "ppe-item-form";

/** The fields of the editor. Kept apart from the panel so they can be shown and tested alone. */
export function ItemFields({ form, error, onChange, onSave }: Pick<Props, "form" | "error" | "onChange" | "onSave">) {
  const set = (patch: Partial<ItemForm>): void => onChange({ ...form, ...patch });
  return (
    <form
      id={FORM_ID}
      className="flex flex-col gap-3"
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
        <Select value={form.area} onChange={(e) => set({ area: e.target.value as BodyArea })}>
          {BODY_AREAS.map((a) => (
            <option key={a} value={a}>{t(`ppe.areas.${a}`)}</option>
          ))}
        </Select>
      </label>
      {error ? <p role="alert" className="text-sm text-bad">{error}</p> : null}
    </form>
  );
}

/** Add or change one item: name, words for the model, where on the body. Opens in a side panel. */
export function ItemEditor({ form, saving, error, dirty = false, onChange, onSave, onCancel }: Props) {
  return (
    <Sheet
      open
      title={t(form.id ? "ppe.editTitle" : "ppe.add")}
      dirty={dirty}
      onClose={onCancel}
      footer={
        <>
          <Button type="button" onClick={onCancel}>{t("ppe.cancel")}</Button>
          <Button type="submit" form={FORM_ID} variant="primary" disabled={saving || !canSave(form)}>{t("ppe.save")}</Button>
        </>
      }
    >
      <ItemFields form={form} error={error} onChange={onChange} onSave={onSave} />
    </Sheet>
  );
}
