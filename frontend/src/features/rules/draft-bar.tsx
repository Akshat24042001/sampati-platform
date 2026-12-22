"use client";

import { useState } from "react";
import { Info } from "@/components/info";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { t, tf } from "@/lib/i18n";
import { useAuth } from "@/stores/auth";
import { changeLabel, fieldLabel, shownFields, valueText, type ItemChange } from "./changes";
import { useChanges, useDiscard, usePublish } from "./queries";

const MANAGE_PERMISSION = "rules.manage";

/** "Draft: 3 changes" with See changes, Publish and Discard. Shown on Rules and Zones while a draft is open. */
export function DraftBar() {
  const canManage = useAuth((s) => s.user?.permissions.includes(MANAGE_PERMISSION) ?? false);
  const changes = useChanges();
  const publish = usePublish();
  const discard = useDiscard();
  const [open, setOpen] = useState(false);
  const [note, setNote] = useState("");
  const data = changes.data;
  if (!canManage || !data || data.draft === null) return null;
  const items = data.changes;
  const error = publish.error?.message ?? discard.error?.message ?? null;

  return (
    <section aria-label={t("rules.draftBar")} className="flex flex-col gap-2 rounded-card border border-short bg-card p-3">
      <div className="flex flex-wrap items-center gap-2">
        <p className="font-semibold">{items.length === 1 ? t("rules.draftCountOne") : tf("rules.draftCount", { n: items.length })}</p>
        <Info text={t("rules.draftHelp")} />
        <Button onClick={() => setOpen(!open)}>{open ? t("rules.hideChanges") : t("rules.seeChanges")}</Button>
        <Input
          aria-label={t("rules.note")}
          placeholder={t("rules.note")}
          className="w-full sm:w-56"
          value={note}
          onChange={(e) => setNote(e.target.value)}
        />
        <Button variant="primary" disabled={publish.isPending} onClick={() => publish.mutate(note, { onSuccess: () => setNote("") })}>
          {t("rules.publish")}
        </Button>
        <Button
          disabled={discard.isPending}
          onClick={() => window.confirm(t("rules.discardSure")) && discard.mutate()}
        >
          {t("rules.discard")}
        </Button>
      </div>
      {publish.isSuccess ? <p role="status" className="text-sm">{t("rules.published")}</p> : null}
      {error ? <p role="alert" className="text-sm text-bad">{error}</p> : null}
      {open ? <ChangeList items={items} /> : null}
    </section>
  );
}

export function ChangeList({ items }: { items: ItemChange[] }) {
  if (items.length === 0) return <p className="text-sm text-soft">{t("rules.noChanges")}</p>;
  return (
    <ul className="flex flex-col gap-2 text-sm">
      {items.map((c) => (
        <li key={`${c.kind}-${c.key}`} className="rounded-control border border-line p-2">
          <p className="font-semibold">
            {t(`rules.kind.${c.kind}`)} {c.name}: {changeLabel(c)}
          </p>
          {c.change === "changed" ? (
            <table className="mt-1 w-full">
              <thead>
                <tr className="text-left text-soft">
                  <th className="font-normal">{t("rules.what")}</th>
                  <th className="font-normal">{t("rules.before")}</th>
                  <th className="font-normal">{t("rules.after")}</th>
                </tr>
              </thead>
              <tbody>
                {shownFields(c.fields).map((f) => (
                  <tr key={f.field}>
                    <td>{fieldLabel(f.field)}</td>
                    <td>{valueText(f.field, f.old)}</td>
                    <td>{valueText(f.field, f.new)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : null}
        </li>
      ))}
    </ul>
  );
}
