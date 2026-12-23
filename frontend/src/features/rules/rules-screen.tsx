"use client";

import { useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { Pencil, Plus } from "lucide-react";
import { Info } from "@/components/info";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Badge, Empty, IconBox, Row, Section } from "@/components/ui/section";
import { Sheet } from "@/components/ui/sheet";
import { useSettings } from "@/features/settings/queries";
import { useCameras } from "@/features/cameras/queries";
import { enabledItems } from "@/features/ppe/form";
import { usePpeItems } from "@/features/ppe/queries";
import { t, tf, type TextKey } from "@/lib/i18n";
import { confirmAction } from "@/lib/notify";
import { useAuth } from "@/stores/auth";
import { notifyApplied, useApply } from "@/features/versions/apply";
import { PendingBanner, usePending } from "@/features/versions/pending-banner";
import { deleteRule, saveRule, useRules, useZoneChoices } from "./queries";
import { limitDefaults } from "./limits";
import { RuleBuilder } from "./rule-builder";
import { ruleIcon } from "./rule-icon";
import { bodyOf, emptyForm, formOf, fullSentence, type RuleBody, type RuleForm } from "./sentence";
import { rulesUsingZone } from "@/features/zones/editor";
import { zoneParams, zonesHref } from "@/features/zones/links";
import { VersionsList } from "./versions-list";

const MANAGE_PERMISSION = "rules.manage";

const SEVERITY_BADGE = {
  high: { tone: "bad", text: "today.problems.severity.high" },
  medium: { tone: "warn", text: "today.problems.severity.medium" },
  low: { tone: "muted", text: "today.problems.severity.low" },
} as const satisfies Record<string, { tone: "bad" | "warn" | "muted"; text: TextKey }>;

function ZoneFilterBar({ name }: { name: string }) {
  return (
    <div className="flex flex-wrap items-center gap-2 border-b border-line bg-tile px-4 py-2 text-sm sm:px-5">
      <span>{tf("rules.showingZone", { zone: name })}</span>
      <Link href="/rules/" className="font-semibold underline">{t("rules.showAll")}</Link>
    </div>
  );
}

/** The rule in words, with the zone name as a link to its camera. */
export function RuleSentence({ text, zone }: { text: string; zone?: { name: string; cameraId: string } }) {
  const at = zone?.name ? text.indexOf(zone.name) : -1;
  if (!zone || at < 0) return <>{text}</>;
  return (
    <>
      {text.slice(0, at)}
      <Link href={zonesHref(zone.cameraId)} className="underline hover:text-ink">{zone.name}</Link>
      {text.slice(at + zone.name.length)}
    </>
  );
}

export function RulesScreen() {
  const canManage = useAuth((s) => s.user?.permissions.includes(MANAGE_PERMISSION) ?? false);
  const cameras = useCameras();
  const zones = useZoneChoices((cameras.data ?? []).map((c) => ({ id: c.id, name: c.name })));
  const defaults = limitDefaults(useSettings().data);
  const rules = useRules();
  const kit = usePpeItems(canManage);
  const kitItems = enabledItems(kit.data ?? []).map((i) => ({ id: i.id, name: i.name }));
  const client = useQueryClient();
  const pending = usePending();
  const save = useApply(
    (a: { id: string | null; body: RuleBody }) => saveRule(a.id, a.body),
    (a) => tf("rules.saved", { name: a.body.name }),
  );
  const remove = useApply((a: { id: string; name: string }) => deleteRule(a.id), (a) => tf("rules.deleted", { name: a.name }));
  const asked = zoneParams(useSearchParams());
  const linked = (): RuleForm | null => (asked.add && asked.zone && canManage ? emptyForm(asked.zone) : null);
  const [form, setForm] = useState<RuleForm | null>(linked);
  const [start, setStart] = useState<RuleForm | null>(linked);
  const zoneName = (id: string): string => zones.find((z) => z.id === id)?.name ?? "";
  const all = rules.data?.rules ?? [];
  const list = asked.zone ? rulesUsingZone(all, asked.zone) : all;
  const addRule = (): void => edit(emptyForm(zones[0]?.id ?? ""));

  function edit(next: RuleForm | null): void {
    save.reset();
    remove.reset();
    setForm(next);
    setStart(next);
  }

  function onSave(f: RuleForm): void {
    const body = bodyOf(f, zoneName(f.zoneId));
    save.mutate({ id: f.id, body }, {
      onSuccess: (out) => {
        edit(null);
        notifyApplied(client, tf("rules.saved", { name: body.name }), out.undoTo);
      },
    });
  }

  async function onDelete(f: RuleForm): Promise<void> {
    if (f.id === null) return;
    const yes = await confirmAction({ title: tf("rules.deleteSure", { name: f.name }), body: t("rules.deleteBody"), confirm: t("common.delete") });
    if (!yes) return;
    remove.mutate({ id: f.id, name: f.name }, {
      onSuccess: (out) => {
        edit(null);
        notifyApplied(client, tf("rules.deleted", { name: f.name }), out.undoTo);
      },
    });
  }

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        title={t("rules.title")}
        sub={<span className="inline-flex items-center gap-2">{t("rules.sub")} <Info text={t("rules.help")} /></span>}
        actions={
          canManage ? (
            <Button variant="primary" onClick={addRule}>
              <Plus className="mr-1.5 size-4" aria-hidden />
              {t("rules.add")}
            </Button>
          ) : null
        }
      />
      <PendingBanner busy={save.isPending || remove.isPending} />
      {rules.isError ? <p role="alert" className="text-bad-text">{rules.error.message}</p> : null}
      <Sheet
        open={form !== null}
        wide
        title={form?.id ? t("rules.editTitle") : t("rules.addTitle")}
        description={t("rules.help")}
        dirty={form !== null && JSON.stringify(form) !== JSON.stringify(start)}
        onClose={() => edit(null)}
      >
        {form ? (
          <RuleBuilder
            form={form}
            zones={zones}
            kitItems={kitItems}
            saving={save.isPending || remove.isPending}
            blocked={pending}
            error={save.error?.message ?? remove.error?.message ?? null}
            defaults={defaults}
            onChange={setForm}
            onSave={() => onSave(form)}
            onDelete={() => void onDelete(form)}
            onCancel={() => edit(null)}
          />
        ) : null}
      </Sheet>
      {rules.data ? (
        <Section title={t("rules.title")} flush>
          {asked.zone ? <ZoneFilterBar name={zoneName(asked.zone)} /> : null}
          {list.length === 0 ? (
            <Empty
              icon={<Plus className="size-8" aria-hidden />}
              title={t(asked.zone ? "rules.noneForZone" : "rules.none")}
              sub={t("rules.noneSub")}
              action={canManage ? <Button variant="primary" onClick={addRule}>{t("rules.add")}</Button> : undefined}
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
                  sub={<RuleSentence text={fullSentence(f, zoneName(f.zoneId))} zone={zones.find((z) => z.id === f.zoneId)} />}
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
      {canManage ? <VersionsList hasDraft={pending} /> : null}
    </div>
  );
}
