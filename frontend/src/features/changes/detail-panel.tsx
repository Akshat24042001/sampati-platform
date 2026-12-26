"use client";

import { Sheet } from "@/components/ui/sheet";
import { dateLocale, t } from "@/lib/i18n";
import { differences, sentence, type Entry } from "./logic";

export const TIME = {
  format: (when: Date) => new Intl.DateTimeFormat(dateLocale(), { dateStyle: "medium", timeStyle: "medium" }).format(when),
};

/** What one change was, with the values before and after when the entry holds them. */
export function DetailPanel({ entry, onClose }: { entry: Entry; onClose: () => void }) {
  const rows = differences(entry);
  return (
    <Sheet open title={sentence(entry)} description={TIME.format(new Date(entry.created_at))} onClose={onClose}>
      {entry.reason && <p className="mb-3 text-sm">{t("changes.reason")}: {entry.reason}</p>}
      {rows.length === 0 ? (
        <p className="text-sm text-soft">{t("changes.noDetails")}</p>
      ) : (
        <dl className="divide-y divide-line text-sm">
          {rows.map((d) => (
            <div key={d.key} className="py-2">
              <dt className="text-xs font-semibold text-soft">{d.key}</dt>
              <dd className="break-words">
                {d.before !== null && <><span className="text-soft">{d.before}</span> <span aria-label={t("changes.to")}>→</span> </>}
                {d.after}
              </dd>
            </div>
          ))}
        </dl>
      )}
    </Sheet>
  );
}
