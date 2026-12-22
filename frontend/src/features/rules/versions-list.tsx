"use client";

import { ChevronDown, Clock, Undo2 } from "lucide-react";
import { Info } from "@/components/info";
import { Button } from "@/components/ui/button";
import { Badge, IconBox, Row } from "@/components/ui/section";
import { t, tf } from "@/lib/i18n";
import { useRestore, useVersions } from "./queries";

const DATE = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

/** Published versions, newest first, with Undo to this version. */
export function VersionsList({ hasDraft }: { hasDraft: boolean }) {
  const versions = useVersions();
  const restore = useRestore();
  const published = (versions.data ?? []).filter((v) => v.status === "published");
  if (published.length === 0) return null;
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
        {restore.error ? <p role="alert" className="px-4 pt-3 text-sm text-bad-text sm:px-5">{restore.error.message}</p> : null}
        {published.map((v) => (
          <Row
            key={v.number}
            icon={<IconBox><Clock className="size-5" aria-hidden /></IconBox>}
            title={<span>{tf("rules.versionN", { n: v.number })}</span>}
            sub={[v.published_at ? DATE.format(new Date(v.published_at)) : "", v.published_by ?? "", v.note ?? ""].filter(Boolean).join(" · ")}
          >
            {v.in_use ? (
              <Badge tone="ok">{t("rules.inUse")}</Badge>
            ) : (
              <Button
                disabled={hasDraft || restore.isPending}
                title={hasDraft ? t("rules.undoBlocked") : undefined}
                onClick={() =>
                  window.confirm(tf("rules.undoSure", { n: v.number })) &&
                  restore.mutate({ number: v.number, note: tf("rules.undoNote", { n: v.number }) })
                }
              >
                <Undo2 className="mr-1.5 size-4" aria-hidden />
                {t("rules.undo")}
              </Button>
            )}
          </Row>
        ))}
      </div>
    </details>
  );
}
