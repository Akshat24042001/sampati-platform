"use client";

import { useState } from "react";
import { Info } from "@/components/info";
import { Button } from "@/components/ui/button";
import { useCameras } from "@/features/cameras/queries";
import { enabledItems } from "@/features/ppe/form";
import { usePpeItems } from "@/features/ppe/queries";
import { t, tf } from "@/lib/i18n";
import { useAuth } from "@/stores/auth";
import { DraftBar } from "./draft-bar";
import { useAllZones, useDeleteRule, useRules, useSaveRule } from "./queries";
import { RuleBuilder } from "./rule-builder";
import { bodyOf, emptyForm, formOf, sentence, type RuleForm } from "./sentence";
import { VersionsList } from "./versions-list";

const MANAGE_PERMISSION = "rules.manage";

export function RulesScreen() {
  const canManage = useAuth((s) => s.user?.permissions.includes(MANAGE_PERMISSION) ?? false);
  const cameras = useCameras();
  const zones = useAllZones((cameras.data ?? []).map((c) => c.id));
  const rules = useRules();
  const kit = usePpeItems(canManage);
  const kitItems = enabledItems(kit.data ?? []).map((i) => ({ id: i.id, name: i.name }));
  const save = useSaveRule();
  const remove = useDeleteRule();
  const [form, setForm] = useState<RuleForm | null>(null);
  const zoneName = (id: string): string => zones.find((z) => z.id === id)?.name ?? "";
  const list = rules.data?.rules ?? [];

  function edit(next: RuleForm | null): void {
    save.reset();
    remove.reset();
    setForm(next);
  }

  return (
    <div className="flex flex-col gap-4">
      <h1 className="flex items-center gap-2 text-[22px] font-semibold tracking-tight md:text-[26px]">
        {t("rules.title")} <Info text={t("rules.help")} />
      </h1>
      <DraftBar />
      {rules.isError ? <p role="alert" className="text-bad">{rules.error.message}</p> : null}
      {rules.data && list.length === 0 ? <p className="text-soft">{t("rules.none")}</p> : null}
      <ul className="flex flex-col gap-2">
        {list.map((r) => {
          const f = formOf(r);
          return (
            <li key={r.rule_key} className="flex flex-wrap items-center gap-2 rounded-card border border-line bg-card p-3">
              <div className="flex min-w-0 flex-1 flex-col">
                <span className="font-semibold">{r.name}</span>
                <span className="text-sm text-soft">{sentence(f, zoneName(f.zoneId))}</span>
              </div>
              {canManage ? <Button onClick={() => edit(f)}>{t("rules.edit")}</Button> : null}
            </li>
          );
        })}
      </ul>
      {canManage && form === null ? (
        <Button variant="primary" className="self-start" onClick={() => edit(emptyForm(zones[0]?.id ?? ""))}>
          {t("rules.add")}
        </Button>
      ) : null}
      {form ? (
        <RuleBuilder
          form={form}
          zones={zones}
          kitItems={kitItems}
          saving={save.isPending}
          error={save.error?.message ?? remove.error?.message ?? null}
          onChange={setForm}
          onSave={() => save.mutate({ id: form.id, body: bodyOf(form, zoneName(form.zoneId)) }, { onSuccess: () => edit(null) })}
          onDelete={() => form.id && remove.mutate(form.id, { onSuccess: () => edit(null) })}
          onCancel={() => edit(null)}
        />
      ) : null}
      {rules.data?.is_draft ? <p className="text-sm text-soft">{tf("rules.inDraft", { n: rules.data.version ?? 0 })}</p> : null}
      {canManage ? <VersionsList hasDraft={rules.data?.is_draft ?? false} /> : null}
    </div>
  );
}
