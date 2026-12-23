"use client";

import { Check, Footprints, Person, Trash, X } from "lucide-react";
import { Info } from "@/components/info";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Segmented } from "@/components/ui/segmented";
import { Switch } from "@/components/ui/switch";
import { t, tf } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { canSave, overlapShare, PERCENT, type CountBy, type Draft } from "./editor";
import type { Counting } from "./queries";

const ICON = "size-4";
const LINK = "cursor-pointer text-sm font-medium text-ink underline underline-offset-2 hover:text-soft";

/** True when the body share typed in is a number in the allowed range. */
export function overlapOk(draft: Draft, counting: Counting): boolean {
  return draft.overlap === null || overlapShare(draft.overlap, counting.min, counting.max) !== null;
}

interface Props {
  draft: Draft;
  counting: Counting;
  saving: boolean;
  /** Old unsaved changes are waiting, so saving is not possible yet. */
  blocked: boolean;
  error: string | null;
  onChange: (draft: Draft) => void;
  onSave: () => void;
  onDelete: () => void;
  onCancel: () => void;
  onChangeShape?: () => void;
}

function CountingChoice({ draft, counting, set }: { draft: Draft; counting: Counting; set: (patch: Partial<Draft>) => void }) {
  const countBy: CountBy = draft.countBy ?? counting.countBy;
  const overlap = draft.overlap ?? String(Math.round(counting.overlap * PERCENT));
  const range = tf("zones.overlapRange", { min: Math.round(counting.min * PERCENT), max: Math.round(counting.max * PERCENT) });
  return (
    <div className="flex flex-col gap-2">
      <span className="flex items-center gap-2 text-sm font-medium">{t("zones.countBy")} <Info text={t("zones.countByHelp")} /></span>
      <Segmented<CountBy>
        label={t("zones.countBy")}
        className="w-full [&>button]:flex-1"
        value={countBy}
        onChange={(v) => set({ countBy: v })}
        options={[
          { value: "feet", label: t("zones.count.feet"), icon: <Footprints className={ICON} aria-hidden /> },
          { value: "body", label: t("zones.count.body"), icon: <Person className={ICON} aria-hidden /> },
        ]}
      />
      {countBy === "body" ? (
        <div className="flex items-center gap-2">
          <Label htmlFor="zone-overlap" className="flex-1">{t("zones.overlap")}</Label>
          <Input id="zone-overlap" inputMode="numeric" className="w-20 text-right" title={range} value={overlap} onChange={(e) => set({ overlap: e.target.value })} />
          <span className="text-sm text-soft">%</span>
        </div>
      ) : null}
      {!overlapOk(draft, counting) ? <p className="text-xs text-bad-text">{range}</p> : null}
    </div>
  );
}

/** Why Save cannot be pressed, in plain words, or null when it can. */
function saveBlocker(draft: Draft, counting: Counting, blocked: boolean): string | null {
  if (blocked) return t("zones.addBlockedPending");
  if (draft.name.trim() === "") return t("zones.needName");
  if (!overlapOk(draft, counting)) return t("zones.needOverlap");
  return canSave(draft) ? null : t("zones.needShape");
}

/** The area's name, then the rarely needed options folded away. */
export function ZoneForm({ draft, counting, saving, blocked, error, onChange, onSave, onDelete, onCancel, onChangeShape }: Props) {
  const set = (patch: Partial<Draft>): void => onChange({ ...draft, ...patch });
  const why = saveBlocker(draft, counting, blocked);
  return (
    <form
      className="flex flex-col gap-4"
      onSubmit={(e) => {
        e.preventDefault();
        if (why === null && !saving) onSave();
      }}
    >
      <div className="flex flex-col gap-1">
        <Label htmlFor="zone-name">{t("zones.name")}</Label>
        <Input id="zone-name" autoFocus placeholder={t("zones.namePlaceholder")} value={draft.name} onChange={(e) => set({ name: e.target.value })} />
      </div>
      {onChangeShape ? <button type="button" className={cn(LINK, "self-start")} onClick={onChangeShape}>{t("zones.changeShape")}</button> : null}
      <details className="rounded-control border border-line" open={draft.ignored || draft.countBy !== null}>
        <summary className="cursor-pointer px-3 py-2 text-sm font-medium">{t("zones.more")}</summary>
        <div className="flex flex-col gap-4 border-t border-line p-3">
          <CountingChoice draft={draft} counting={counting} set={set} />
          <label className="flex items-start gap-3">
            <Switch checked={draft.ignored} onChange={(on) => set({ ignored: on })} label={t("zones.ignore")} />
            <span className="min-w-0">
              <span className="block text-sm font-medium">{t("zones.ignore")}</span>
              <span className="block text-sm text-soft">{t("zones.ignoredNote")} {t("zones.ignoreHelp")}</span>
            </span>
          </label>
        </div>
      </details>
      {error ? <p role="alert" className="text-sm text-bad-text">{error}</p> : null}
      {why !== null && !saving ? <p className="text-sm text-soft">{why}</p> : null}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" variant="primary" className="flex-1" disabled={why !== null || saving} title={why ?? undefined}>
          <Check className="mr-1.5 size-4" aria-hidden />
          {saving ? t("common.saving") : t("zones.save")}
        </Button>
        {draft.id !== null ? (
          <Button type="button" disabled={saving || blocked} title={blocked ? t("zones.addBlockedPending") : undefined} onClick={onDelete} aria-label={tf("zones.deleteNamed", { name: draft.name })}>
            <Trash className="mr-1.5 size-4 text-bad" aria-hidden />
            {t("common.delete")}
          </Button>
        ) : null}
        <Button type="button" onClick={onCancel} disabled={saving}>
          <X className="mr-1.5 size-4" aria-hidden />
          {t("zones.cancel")}
        </Button>
      </div>
    </form>
  );
}
