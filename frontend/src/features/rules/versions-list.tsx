"use client";

import { ChevronDown, Clock, Undo2 } from "lucide-react";
import { Info } from "@/components/info";
import { Button } from "@/components/ui/button";
import { Badge, IconBox, Row } from "@/components/ui/section";
import { DAY_TIME, formatWhen, t, tf } from "@/lib/i18n";
import { confirmAction, notify } from "@/lib/notify";
import { useRestore, useVersions } from "./queries";
import { actorName } from "@/features/changes/logic";

const DATE = { format: (when: Date) => formatWhen(when, DAY_TIME) };

/** Every saved change, newest first, with Go back to this. Collapsed by default. */
export function VersionsList({ hasDraft }: { hasDraft: boolean }) {
  const versions = useVersions();
  const restore = useRestore();
  const published = (versions.data ?? []).filter((v) => v.status === "published");
  if (published.length === 0) return null;

  async function goBack(n: number, label: string): Promise<void> {
    const yes = await confirmAction({ title: t("rules.undoSure"), body: label, confirm: t("rules.undo"), danger: false });
    if (!yes) return;
    restore.mutate(
      { number: n, note: tf("rules.undoNote", { note: label }) },
      { onSuccess: () => notify(t("versions.undone"), "ok"), onError: (err) => notify(err.message, "error") },
    );
  }

  return (
    <details className="group overflow-hidden rounded-card border border-line bg-card shadow-card">
      <summary className="flex min-h-14 cursor-pointer list-none items-center justify-between gap-3 px-4 py-3 sm:px-5 [&::-webkit-details-marker]:hidden">
        <span className="min-w-0">
          <span className="flex items-center gap-2 text-[15px] font-semibold">
            {t("rules.history")} <Info text={t("rules.versionsHelp")} />
          </span>
          <span className="mt-0.5 block text-sm text-soft">{t("rules.historySub")}</span>
        </span>
        <ChevronDown className="size-5 shrink-0 text-soft transition-transform group-open:rotate-180" aria-hidden />
      </summary>
      <div className="border-t border-line">
        {published.map((v) => {
          const label = v.note ?? tf("rules.versionN", { n: v.number });
          return (
            <Row
              key={v.number}
              icon={<IconBox><Clock className="size-5" aria-hidden /></IconBox>}
              title={<span>{label}</span>}
              sub={[v.published_at ? DATE.format(new Date(v.published_at)) : "", actorName(v.published_by ?? "")].filter(Boolean).join(" · ")}
            >
              {v.in_use ? (
                <Badge tone="ok">{t("rules.inUse")}</Badge>
              ) : (
                <Button
                  disabled={hasDraft || restore.isPending}
                  title={hasDraft ? t("rules.undoBlocked") : undefined}
                  onClick={() => void goBack(v.number, label)}
                >
                  <Undo2 className="mr-1.5 size-4" aria-hidden />
                  {restore.isPending && restore.variables?.number === v.number ? t("common.saving") : t("rules.undo")}
                </Button>
              )}
            </Row>
          );
        })}
      </div>
    </details>
  );
}
