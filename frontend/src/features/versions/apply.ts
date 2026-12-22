"use client";

import { useMutation, useQueryClient, type QueryClient } from "@tanstack/react-query";
import { ApiFailure, discardDraft, fetchChanges, publishDraft, restoreVersion, type Changes } from "@/features/rules/queries";
import { changeLabel } from "@/features/rules/changes";
import { t, tf } from "@/lib/i18n";
import { notify } from "@/lib/notify";

/** What an instant save gives back: the saved thing and the earlier point Undo goes back to. */
export interface Applied<T> {
  result: T;
  undoTo: number | null;
}

/** Undo goes back to the setup in use before this save. Nothing to go back to on the very first save. */
export function undoTarget(before: number | null, published: number): number | null {
  return before !== null && before !== published ? before : null;
}

const RULE_LINK = /^The rule (.+) points at a zone that was removed/;

/** The server reason in the owner's words. A rule that still uses a removed zone is named. */
export function plainError(message: string): string {
  const found = RULE_LINK.exec(message);
  return found ? tf("versions.ruleUsesZone", { rule: found[1] }) : message;
}

/** "Zone Office floor removed, Rule Packing changed" for the unsaved-changes banner. */
export function pendingText(changes: Changes): string {
  return changes.changes.map((c) => tf("versions.item", { kind: t(`rules.kind.${c.kind}`), name: c.name, change: changeLabel(c) })).join(", ");
}

/**
 * Make one change and put it to use at once: change, then publish with a short note.
 * Refuses when old unsaved changes are waiting, so they are never published by surprise.
 * If publishing fails, the change is thrown away, so nothing is left half done.
 */
export async function applyChange<T>(change: () => Promise<T>, note: string): Promise<Applied<T>> {
  const before = await fetchChanges();
  if (before.draft !== null) throw new ApiFailure(t("versions.pendingFirst"));
  const result = await change();
  try {
    const version = await publishDraft(note);
    return { result, undoTo: undoTarget(before.base, version.number) };
  } catch (err) {
    await discardDraft().catch(() => undefined);
    throw new ApiFailure(plainError(err instanceof Error ? err.message : String(err)));
  }
}

export async function refreshAll(client: QueryClient): Promise<void> {
  await Promise.all(["rules", "versions", "zones"].map((k) => client.invalidateQueries({ queryKey: [k] })));
}

/** "Zone Pantry door saved" with Undo. Undo brings back the earlier setup for all cameras. */
export function notifyApplied(client: QueryClient, text: string, undoTo: number | null): void {
  if (undoTo === null) {
    notify(text, "ok");
    return;
  }
  notify(text, "ok", {
    label: t("common.undo"),
    run: async () => {
      try {
        await restoreVersion(undoTo, tf("versions.undoNote", { note: text }));
        notify(t("versions.undone"), "ok");
      } catch (err) {
        notify(err instanceof Error ? err.message : t("common.failed"), "error");
      } finally {
        await refreshAll(client);
      }
    },
  });
}

/** One instant save. Lists are fetched again whether it worked or not. */
export function useApply<A, T>(fn: (arg: A) => Promise<T>, note: (arg: A) => string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (arg: A) => applyChange(() => fn(arg), note(arg)),
    onSettled: () => refreshAll(client),
  });
}
