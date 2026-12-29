"use client";

import { Sheet } from "@/components/ui/sheet";
import { DAY_TIME, formatWhen, serverText, t } from "@/lib/i18n";
import { differences, sentence, storedWord, type Entry, type SettingNames } from "./logic";

export const TIME = {
  format: (when: Date) => formatWhen(when, { ...DAY_TIME, second: "2-digit" }),
};

/** What one change was, with the values before and after when the entry holds them. */
export function DetailPanel({ entry, settings, onClose }: { entry: Entry; settings?: SettingNames; onClose: () => void }) {
  const rows = differences(entry);
  return (
    <Sheet open title={sentence(entry, settings)} description={TIME.format(new Date(entry.created_at))} onClose={onClose}>
      {entry.reason && <p className="mb-3 text-sm">{t("changes.reason")}: {storedWord(entry.reason) ?? serverText(entry.reason)}</p>}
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
