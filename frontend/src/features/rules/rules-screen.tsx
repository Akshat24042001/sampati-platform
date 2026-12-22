"use client";

import { useState } from "react";
import { Pencil, Plus } from "lucide-react";
import { Info } from "@/components/info";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Badge, Empty, IconBox, Row, Section } from "@/components/ui/section";
import { useCameras } from "@/features/cameras/queries";
import { enabledItems } from "@/features/ppe/form";
import { usePpeItems } from "@/features/ppe/queries";
import { t, tf, type TextKey } from "@/lib/i18n";
import { useAuth } from "@/stores/auth";
import { DraftBar } from "./draft-bar";
import { useAllZones, useDeleteRule, useRules, useSaveRule } from "./queries";
import { RuleBuilder } from "./rule-builder";
import { ruleIcon } from "./rule-icon";
import { bodyOf, emptyForm, formOf, sentence, type RuleForm } from "./sentence";
import { VersionsList } from "./versions-list";

const MANAGE_PERMISSION = "rules.manage";

const SEVERITY_BADGE = {
  high: { tone: "bad", text: "today.problems.severity.high" },
  medium: { tone: "warn", text: "today.problems.severity.medium" },
  low: { tone: "muted", text: "today.problems.severity.low" },
} as const satisfies Record<string, { tone: "bad" | "warn" | "muted"; text: TextKey }>;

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
  const addRule = (): void => edit(emptyForm(zones[0]?.id ?? ""));

  function edit(next: RuleForm | null): void {
    save.reset();
    remove.reset();
    setForm(next);
  }

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        title={t("rules.title")}
        sub={<span className="inline-flex items-center gap-2">{t("rules.sub")} <Info text={t("rules.help")} /></span>}
        actions={
          canManage && form === null ? (
            <Button variant="primary" onClick={addRule}>
              <Plus className="mr-1.5 size-4" aria-hidden />
              {t("rules.add")}
            </Button>
          ) : null
        }
      />
      <DraftBar />
      {rules.isError ? <p role="alert" className="text-bad-text">{rules.error.message}</p> : null}
      {rules.data?.is_draft ? <p className="text-sm text-soft">{tf("rules.inDraft", { n: rules.data.version ?? 0 })}</p> : null}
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
      {rules.data ? (
        <Section title={t("rules.title")} flush>
          {list.length === 0 ? (
            <Empty
              icon={<Plus className="size-8" aria-hidden />}
              title={t("rules.none")}
              action={canManage && form === null ? <Button variant="primary" onClick={addRule}>{t("rules.add")}</Button> : undefined}
            />
          ) : (
            list.map((r) => {
              const f = formOf(r);
              const Icon = ruleIcon(r.measure, r.compare, r.value);
              const sev = SEVERITY_BADGE[r.severity as keyof typeof SEVERITY_BADGE] ?? SEVERITY_BADGE.low;
              return (
                <Row
                  key={r.rule_key}
                  icon={<IconBox><Icon className="size-5" aria-hidden /></IconBox>}
                  title={<span>{r.name}</span>}
                  sub={sentence(f, zoneName(f.zoneId))}
                >
                  <Badge tone={sev.tone}>{t(sev.text)}</Badge>
                  {canManage ? (
                    <Button onClick={() => edit(f)}>
                      <Pencil className="mr-1.5 size-4" aria-hidden />
                      {t("rules.edit")}
                    </Button>
                  ) : null}
                </Row>
              );
            })
          )}
        </Section>
      ) : null}
      {canManage ? <VersionsList hasDraft={rules.data?.is_draft ?? false} /> : null}
    </div>
  );
}
