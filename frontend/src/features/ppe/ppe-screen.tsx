"use client";

import { useState } from "react";
import { Info } from "@/components/info";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { t } from "@/lib/i18n";
import { useAuth } from "@/stores/auth";
import { bodyOfItem, emptyItem, formOfItem, type ItemForm } from "./form";
import { ItemEditor } from "./item-editor";
import { MANAGE_PERMISSION, usePpeItems, useSaveItem, type PpeItem } from "./queries";
import { TestPanel } from "./test-panel";

const BADGE = "rounded-full border border-line px-2 py-0.5 text-xs font-semibold text-soft";

export function ItemRow({ item, busy, onEdit, onSwitch }: { item: PpeItem; busy: boolean; onEdit: () => void; onSwitch: () => void }) {
  return (
    <li className="flex flex-wrap items-center gap-2 border-t border-line py-2.5 first:border-t-0">
      <div className="flex min-w-0 flex-1 flex-col">
        <span className="flex items-center gap-2 font-semibold">
          {item.name} {item.preview ? <span className={BADGE}>{t("ppe.preview")}</span> : null}
          {item.enabled ? null : <span className={BADGE}>{t("ppe.off")}</span>}
        </span>
        <span className="text-sm text-soft">
          {t(`ppe.areas.${item.body_area}`)} · {item.words}
        </span>
      </div>
      <Button onClick={onEdit}>{t("ppe.edit")}</Button>
      <Button disabled={busy} onClick={onSwitch}>{item.enabled ? t("ppe.switchOff") : t("ppe.switchOn")}</Button>
    </li>
  );
}

export function PpeScreen() {
  const allowed = useAuth((s) => s.user?.permissions.includes(MANAGE_PERMISSION) ?? false);
  const items = usePpeItems(allowed);
  const save = useSaveItem();
  const [form, setForm] = useState<ItemForm | null>(null);
  const list = items.data ?? [];

  function edit(next: ItemForm | null): void {
    save.reset();
    setForm(next);
  }

  return (
    <div className="flex flex-col gap-4">
      <h1 className="flex items-center gap-2 text-[22px] font-semibold tracking-tight md:text-[26px]">
        {t("ppe.title")} <span className={BADGE}>{t("ppe.preview")}</span> <Info text={t("ppe.introHelp")} />
      </h1>
      <p className="text-soft">{t("ppe.intro")}</p>
      {items.isPending && allowed ? <p role="status">{t("ppe.loading")}</p> : null}
      {items.isError ? (
        <p role="alert">
          {t("ppe.loadFailed")} <Button onClick={() => void items.refetch()}>{t("ppe.retry")}</Button>
        </p>
      ) : null}
      {list.length > 0 ? (
        <Card>
          <h2 className="text-[17px] font-semibold">{t("ppe.items")}</h2>
          <ul>
            {list.map((item) => (
              <ItemRow
                key={item.id}
                item={item}
                busy={save.isPending}
                onEdit={() => edit(formOfItem(item))}
                onSwitch={() => save.mutate({ id: item.id, body: { enabled: !item.enabled } })}
              />
            ))}
          </ul>
        </Card>
      ) : null}
      {form ? (
        <ItemEditor
          form={form}
          saving={save.isPending}
          error={save.error?.message ?? null}
          onChange={setForm}
          onSave={() => save.mutate({ id: form.id, body: form.id ? { ...bodyOfItem(form), enabled: undefined } : bodyOfItem(form) }, { onSuccess: () => edit(null) })}
          onCancel={() => edit(null)}
        />
      ) : allowed ? (
        <Button variant="primary" className="self-start" onClick={() => edit(emptyItem())}>{t("ppe.add")}</Button>
      ) : null}
      {list.length > 0 ? <TestPanel items={list} /> : null}
    </div>
  );
}
