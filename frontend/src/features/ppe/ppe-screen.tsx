"use client";

import { Loading } from "@/components/ui/loading";
import { useState } from "react";
import { Pencil, Plus } from "lucide-react";
import { Info } from "@/components/info";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Badge, Empty, IconBox } from "@/components/ui/section";
import { Switch } from "@/components/ui/switch";
import { t, tf } from "@/lib/i18n";
import { notify } from "@/lib/notify";
import { cn } from "@/lib/utils";
import { useAuth } from "@/stores/auth";
import { bodyOfItem, emptyItem, formOfItem, type ItemForm } from "./form";
import { ItemIcon } from "./icons";
import { ItemEditor } from "./item-editor";
import { MANAGE_PERMISSION, usePpeItems, useSaveItem, type PpeItem } from "./queries";
import { TestPanel } from "./test-panel";
import { itemName } from "@/features/ppe/names";

export function ItemRow({ item, busy, editing = false, onEdit, onSwitch }: { item: PpeItem; busy: boolean; editing?: boolean; onEdit: () => void; onSwitch: () => void }) {
  return (
    <li className={cn("flex flex-col gap-3 rounded-card border border-line bg-card p-4 shadow-card", item.enabled ? "" : "opacity-80", editing && "border-forest ring-2 ring-forest/30")}>
      <div className="flex items-start gap-3">
        <IconBox size="lg" tone={item.enabled ? "ok" : "muted"}>
          <ItemIcon name={item.name} words={item.words} className="size-7" />
        </IconBox>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2 font-semibold">
            <span className="text-[15px]">{itemName(item.name)}</span>
            {item.preview ? <Badge tone="warn">{t("ppe.preview")}</Badge> : null}
            {item.enabled ? null : <Badge>{t("ppe.off")}</Badge>}
          </div>
          <p className="mt-0.5 text-sm text-soft">
            {t(`ppe.areas.${item.body_area}`)} · {item.words}
          </p>
        </div>
      </div>
      <div className="flex items-center justify-between gap-3 border-t border-line pt-3">
        <Switch checked={item.enabled} disabled={busy} label={tf("ppe.switchLabel", { item: itemName(item.name) })} onChange={onSwitch} />
        <Button aria-label={tf("ppe.editLabel", { item: itemName(item.name) })} onClick={onEdit}>
          <Pencil className="size-4" aria-hidden />
          <span className="ml-2">{t("ppe.edit")}</span>
        </Button>
      </div>
    </li>
  );
}

export function PpeScreen() {
  const allowed = useAuth((s) => s.user?.permissions.includes(MANAGE_PERMISSION) ?? false);
  const items = usePpeItems(allowed);
  const save = useSaveItem();
  const [form, setForm] = useState<ItemForm | null>(null);
  const list = items.data ?? [];
  const original = form?.id ? list.find((i) => i.id === form.id) : undefined;
  const isDirty = form !== null && JSON.stringify(form) !== JSON.stringify(original ? formOfItem(original) : emptyItem());

  function edit(next: ItemForm | null): void {
    save.reset();
    setForm(next);
  }

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        title={t("ppe.title")}
        sub={
          <span className="inline-flex items-center gap-2">
            {t("ppe.sub")} <Badge tone="warn">{t("ppe.preview")}</Badge> <Info text={t("ppe.introHelp")} />
          </span>
        }
        actions={
          allowed ? (
            <Button variant="primary" onClick={() => edit(emptyItem())}>
              <Plus className="mr-1.5 size-4" aria-hidden />
              {t("ppe.add")}
            </Button>
          ) : null
        }
      />
      {items.isPending && allowed ? <Loading label={t("ppe.loading")} /> : null}
      {items.isError ? (
        <p role="alert" className="flex flex-wrap items-center gap-2 text-bad-text">
          {t("ppe.loadFailed")} <Button onClick={() => void items.refetch()}>{t("ppe.retry")}</Button>
        </p>
      ) : null}
      {items.isSuccess && list.length === 0 ? (
        <div className="rounded-card border border-line bg-card shadow-card">
          <Empty icon={<Plus className="size-8" aria-hidden />} title={t("ppe.noneYet")} sub={t("ppe.noneNext")} />
        </div>
      ) : null}
      {list.length > 0 ? (
        <ul aria-label={t("ppe.items")} className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {list.map((item) => (
            <ItemRow
              key={item.id}
              item={item}
              busy={save.isPending}
              editing={form?.id === item.id}
              onEdit={() => edit(formOfItem(item))}
              onSwitch={() => save.mutate({ id: item.id, body: { enabled: !item.enabled } }, {
                onSuccess: () => notify(tf(item.enabled ? "common.switchedOffNamed" : "common.switchedOnNamed", { name: itemName(item.name) })),
                onError: () => notify(t("common.failed"), "error"),
              })}
            />
          ))}
          {allowed ? (
            <li>
              <button
                type="button"
                onClick={() => edit(emptyItem())}
                className="flex min-h-32 w-full cursor-pointer flex-col items-center justify-center gap-2 rounded-card border-2 border-dashed border-line-strong p-4 text-sm font-semibold text-soft hover:text-ink"
              >
                <Plus className="size-6" aria-hidden />
                {t("ppe.add")}
              </button>
            </li>
          ) : null}
        </ul>
      ) : null}
      {form ? (
        <ItemEditor
          form={form}
          saving={save.isPending}
          dirty={isDirty}
          error={save.error?.message ?? null}
          onChange={setForm}
          onSave={() => save.mutate({ id: form.id, body: form.id ? { ...bodyOfItem(form), enabled: undefined } : bodyOfItem(form) }, { onSuccess: () => { notify(tf("common.savedNamed", { name: itemName(form.name) })); edit(null); } })}
          onCancel={() => edit(null)}
        />
      ) : null}
      {list.length > 0 ? <TestPanel items={list} /> : null}
    </div>
  );
}
