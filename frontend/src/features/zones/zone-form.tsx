"use client";

import { Check, Footprints, Person, Trash, X } from "lucide-react";
import { Info } from "@/components/info";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Segmented } from "@/components/ui/segmented";
import { t, tf } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { canSave, MAX_PEOPLE, overlapShare, PEOPLE_PURPOSES, peopleOk, PERCENT, PURPOSES, type CountBy, type Draft, type Purpose } from "./editor";
import { PurposeIcon } from "./purpose-icon";
import { canAlert } from "./purposes";
import type { Counting } from "./queries";

const ICON = "size-4";
const LINK = "cursor-pointer text-sm font-medium text-ink underline underline-offset-2 hover:text-soft";

const alertLine = (purpose: Purpose): string => (canAlert(purpose) ? t(`zones.alertLine.${purpose}`) : "");

/** True when the body share typed in is a number in the allowed range. */
export function overlapOk(draft: Draft, counting: Counting): boolean {
  return draft.overlap === null || overlapShare(draft.overlap, counting.min, counting.max) !== null;
}

/** Step 1: what the area is for. One card per purpose, one line each. */
export function PurposePicker({ value, onPick }: { value: Purpose | null; onPick: (purpose: Purpose) => void }) {
  return (
    <ul className="grid gap-2 sm:grid-cols-2">
      {PURPOSES.map((p) => (
        <li key={p}>
          <button
            type="button"
            aria-pressed={value === p}
            onClick={() => onPick(p)}
            className={cn(
              "flex h-full w-full cursor-pointer items-start gap-3 rounded-card border p-3 text-left hover:border-line-strong hover:bg-paper",
              value === p ? "border-ink" : "border-line",
              p === "ignore" && "text-soft",
            )}
          >
            <span className="mt-0.5 shrink-0"><PurposeIcon purpose={p} className="size-5" /></span>
            <span className="min-w-0">
              <span className="block font-semibold text-ink">{t(`zones.purpose.${p}.name`)}</span>
              <span className="block text-sm text-soft">{t(`zones.purpose.${p}.line`)}</span>
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}

interface Props {
  draft: Draft;
  counting: Counting;
  saving: boolean;
  /** Old unsaved changes are waiting, so saving is not possible yet. */
  blocked: boolean;
  error: string | null;
  /** History line and the number to offer for the purpose, when there is one. */
  hint?: { text: string; use: number | null } | null;
  /** "Also alert me", for new zones only. Null hides it. */
  alert: boolean | null;
  onAlert: (on: boolean) => void;
  onChange: (draft: Draft) => void;
  onSave: () => void;
  onDelete: () => void;
  onCancel: () => void;
  onChangeShape?: () => void;
  onChangePurpose?: () => void;
}

function People({ draft, hint, set }: { draft: Draft; hint: Props["hint"]; set: (patch: Partial<Draft>) => void }) {
  const most = draft.purpose === "capacity";
  return (
    <div className="flex flex-col gap-1">
      <span className="flex items-center gap-2">
        <Label htmlFor="zone-people">{t(most ? "zones.atMost" : "zones.atLeast")}</Label>
        <Info text={t(most ? "zones.atMostHelp" : "zones.atLeastHelp")} />
      </span>
      <Input id="zone-people" inputMode="numeric" className="w-28" placeholder={most ? "" : "1"} value={draft.people} onChange={(e) => set({ people: e.target.value })} />
      {!peopleOk(draft) && draft.people.trim() !== "" ? <p className="text-xs text-bad-text">{tf("zones.peopleBad", { max: MAX_PEOPLE })}</p> : null}
      {hint ? (
        <p className="flex flex-wrap items-center gap-2 text-xs text-soft">
          {hint.text} <Info text={t("zones.typical.help")} />
          {hint.use !== null ? (
            <button type="button" className={LINK} onClick={() => set({ people: String(hint.use) })}>{tf("zones.typical.use", { n: hint.use })}</button>
          ) : null}
        </p>
      ) : null}
    </div>
  );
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

/** Step 3: name, the purpose's number when it has one, counting and the starting alert. */
export function ZoneForm({ draft, counting, saving, blocked, error, hint, alert, onAlert, onChange, onSave, onDelete, onCancel, onChangeShape, onChangePurpose }: Props) {
  const set = (patch: Partial<Draft>): void => onChange({ ...draft, ...patch });
  const ready = canSave(draft) && overlapOk(draft, counting) && !blocked;
  return (
    <form
      className="flex flex-col gap-4"
      onSubmit={(e) => {
        e.preventDefault();
        if (ready && !saving) onSave();
      }}
    >
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
        <span className="inline-flex items-center gap-2 font-semibold">
          <PurposeIcon purpose={draft.purpose} />
          {t(`zones.purpose.${draft.purpose}.name`)}
        </span>
        {onChangePurpose ? <button type="button" className={LINK} onClick={onChangePurpose}>{t("zones.changePurpose")}</button> : null}
        {onChangeShape ? <button type="button" className={LINK} onClick={onChangeShape}>{t("zones.changeShape")}</button> : null}
      </div>
      <div className="flex flex-col gap-1">
        <Label htmlFor="zone-name">{t("zones.name")}</Label>
        <Input id="zone-name" value={draft.name} onChange={(e) => set({ name: e.target.value })} />
      </div>
      {PEOPLE_PURPOSES.includes(draft.purpose) ? <People draft={draft} hint={hint} set={set} /> : null}
      {draft.purpose !== "ignore" ? <CountingChoice draft={draft} counting={counting} set={set} /> : null}
      {alert !== null && canAlert(draft.purpose) ? (
        <label className="flex items-start gap-3 rounded-control border border-line p-3">
          <input type="checkbox" className="mt-1 size-4 cursor-pointer accent-ink" checked={alert} onChange={(e) => onAlert(e.target.checked)} />
          <span className="min-w-0">
            <span className="flex items-center gap-2 font-medium">{t("zones.alsoAlert")} <Info text={t("zones.alsoAlertHelp")} /></span>
            <span className="block text-sm text-soft">{alertLine(draft.purpose)}</span>
          </span>
        </label>
      ) : null}
      {blocked ? <p className="text-sm text-short-text">{t("versions.pendingFirst")}</p> : null}
      {error ? <p role="alert" className="text-sm text-bad-text">{error}</p> : null}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" variant="primary" className="flex-1" disabled={!ready || saving}>
          <Check className="mr-1.5 size-4" aria-hidden />
          {saving ? t("common.saving") : t("zones.save")}
        </Button>
        {draft.id !== null ? (
          <Button type="button" disabled={saving || blocked} onClick={onDelete} aria-label={tf("zones.deleteNamed", { name: draft.name })}>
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
