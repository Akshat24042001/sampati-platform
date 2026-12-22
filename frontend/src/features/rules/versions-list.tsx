"use client";

import { Info } from "@/components/info";
import { Button } from "@/components/ui/button";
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
    <section className="flex flex-col gap-2">
      <h2 className="flex items-center gap-2 text-lg font-semibold">
        {t("rules.versions")} <Info text={t("rules.versionsHelp")} />
      </h2>
      {restore.error ? <p role="alert" className="text-sm text-bad">{restore.error.message}</p> : null}
      <ul className="flex flex-col gap-1">
        {published.map((v) => (
          <li key={v.number} className="flex flex-wrap items-center gap-2 rounded-control border border-line bg-card p-2 text-sm">
            <span className="font-semibold">{tf("rules.versionN", { n: v.number })}</span>
            <span className="text-soft">{v.published_at ? DATE.format(new Date(v.published_at)) : ""}</span>
            <span className="text-soft">{v.published_by ?? ""}</span>
            {v.note ? <span>{v.note}</span> : null}
            {v.in_use ? (
              <span className="rounded-control bg-okbg px-2 text-ok-text">{t("rules.inUse")}</span>
            ) : (
              <Button
                className="ml-auto"
                disabled={hasDraft || restore.isPending}
                title={hasDraft ? t("rules.undoBlocked") : undefined}
                onClick={() =>
                  window.confirm(tf("rules.undoSure", { n: v.number })) &&
                  restore.mutate({ number: v.number, note: tf("rules.undoNote", { n: v.number }) })
                }
              >
                {t("rules.undo")}
              </Button>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
