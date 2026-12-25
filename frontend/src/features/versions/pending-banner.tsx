"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { TriangleExclamationPoint } from "lucide-react";
import { Info } from "@/components/info";
import { Button } from "@/components/ui/button";
import { IconBox } from "@/components/ui/section";
import { Sheet } from "@/components/ui/sheet";
import { ChangeList } from "@/features/rules/change-list";
import { discardDraft, publishDraft, useChanges } from "@/features/rules/queries";
import { t, tf } from "@/lib/i18n";
import { confirmAction, notify } from "@/lib/notify";
import { useAuth } from "@/stores/auth";
import { pendingText, plainError, refreshAll } from "./apply";

const MANAGE_PERMISSION = "rules.manage";

/** True when old unsaved changes are waiting. Saving is blocked until they are applied or thrown away. */
export function usePending(): boolean {
  const canManage = useAuth((s) => s.user?.permissions.includes(MANAGE_PERMISSION) ?? false);
  const changes = useChanges(canManage);
  return (changes.data?.draft ?? null) !== null;
}

/** One amber banner for changes made earlier and never applied, with Apply now and Throw away. */
export function PendingBanner({ busy = false }: { busy?: boolean }) {
  const canManage = useAuth((s) => s.user?.permissions.includes(MANAGE_PERMISSION) ?? false);
  const changes = useChanges(canManage);
  const client = useQueryClient();
  const [open, setOpen] = useState(false);
  const act = useMutation({
    mutationFn: (apply: boolean) => (apply ? publishDraft(t("versions.applyNote")).then(() => undefined) : discardDraft()),
    onSuccess: (_, apply) => notify(t(apply ? "versions.applied" : "versions.thrown"), "ok"),
    onError: (err) => notify(plainError(err.message), "error"),
    onSettled: () => refreshAll(client),
  });
  const data = changes.data;
  if (busy || !canManage || !data || data.draft === null) return null;

  async function run(apply: boolean): Promise<void> {
    const yes = await confirmAction(
      apply
        ? { title: t("versions.applySure"), confirm: t("versions.applyNow"), danger: false }
        : { title: t("versions.throwSure"), body: t("versions.throwBody"), confirm: t("versions.throwAway") },
    );
    if (yes) act.mutate(apply);
  }

  return (
    <section aria-label={t("versions.pendingLabel")} className="flex flex-col gap-3 rounded-card border-2 border-short bg-shortbg p-4 shadow-card">
      <div className="flex flex-wrap items-center gap-3">
        <IconBox tone="warn"><TriangleExclamationPoint className="size-5" aria-hidden /></IconBox>
        <p className="flex min-w-0 flex-1 items-center gap-2 font-semibold text-short-text">
          {tf("versions.pendingTitle", { list: pendingText(data) })}
          <Info text={t("versions.pendingHelp")} />
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="primary" className="flex-1 sm:flex-none" disabled={act.isPending} onClick={() => void run(true)}>
          {act.isPending && act.variables ? t("common.saving") : t("versions.applyNow")}
        </Button>
        <Button className="flex-1 sm:flex-none" disabled={act.isPending} onClick={() => void run(false)}>
          {t("versions.throwAway")}
        </Button>
        <Button className="sm:ml-auto" onClick={() => setOpen(true)}>{t("versions.details")}</Button>
      </div>
      <Sheet open={open} title={t("versions.pendingLabel")} onClose={() => setOpen(false)}>
        <ChangeList items={data.changes} />
      </Sheet>
    </section>
  );
}
