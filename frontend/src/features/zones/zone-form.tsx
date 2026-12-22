"use client";

import type { ReactNode } from "react";
import { Ban, Check, Footprints, Person, Trash, UserCheck, Users, X } from "lucide-react";
import { Info } from "@/components/info";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Segmented } from "@/components/ui/segmented";
import { t, tf } from "@/lib/i18n";
import { canSave, MIN_CORNERS, overlapShare, PERCENT, removeCorner, typeLimits, zoneType, type CountBy, type Draft, type ZoneType } from "./editor";
import type { Counting } from "./queries";

interface Props {
  draft: Draft;
  counting: Counting;
  drawing: boolean;
  saving: boolean;
  /** Old unsaved changes are waiting, so saving is not possible yet. */
  blocked: boolean;
  error: string | null;
  onChange: (draft: Draft) => void;
  onSave: () => void;
  onDelete: () => void;
  onCancel: () => void;
  onFinish: () => void;
}

const ICON = "size-4";
const TYPE_ICONS: Record<ZoneType, ReactNode> = {
  normal: <Users className={ICON} aria-hidden />,
  restricted: <Ban className={ICON} aria-hidden />,
  staffed: <UserCheck className={ICON} aria-hidden />,
};

/** True when the body share typed in is a number in the allowed range. */
export function overlapOk(draft: Draft, counting: Counting): boolean {
  return draft.overlap === null || overlapShare(draft.overlap, counting.min, counting.max) !== null;
}

/** Name, type, people limits and how a person counts as inside, for the zone open on the picture. */
export function ZoneForm({ draft, counting, drawing, saving, blocked, error, onChange, onSave, onDelete, onCancel, onFinish }: Props) {
  const set = (patch: Partial<Draft>): void => onChange({ ...draft, ...patch });
  const type = zoneType(draft);
  const countBy: CountBy = draft.countBy ?? counting.countBy;
  const overlap = draft.overlap ?? String(Math.round(counting.overlap * PERCENT));
  const ready = canSave(draft) && overlapOk(draft, counting) && !drawing && !blocked;
  return (
    <form
      className="flex flex-col gap-4"
      onSubmit={(e) => {
        e.preventDefault();
        if (ready && !saving) onSave();
      }}
    >
      <p className="rounded-control bg-tile px-3 py-2 text-sm text-soft">
        {drawing ? t("zones.drawHint") : draft.polygon.length < MIN_CORNERS ? tf("zones.needCorners", { n: MIN_CORNERS }) : t("zones.dragHelp")}
      </p>
      {drawing ? (
        <div className="flex flex-wrap gap-2">
          <Button type="button" variant="primary" disabled={draft.polygon.length < MIN_CORNERS} onClick={onFinish}>
            <Check className="mr-1.5 size-4" aria-hidden />
            {t("zones.finish")}
          </Button>
          <Button type="button" disabled={draft.polygon.length === 0} onClick={() => set({ polygon: removeCorner(draft.polygon, draft.polygon.length - 1) })}>
            {t("zones.undoCorner")}
          </Button>
        </div>
      ) : null}
      <div className="flex flex-col gap-1">
        <Label htmlFor="zone-name">{t("zones.name")}</Label>
        <Input id="zone-name" value={draft.name} onChange={(e) => set({ name: e.target.value })} />
      </div>
      <div className="flex flex-col gap-1">
        <span className="flex items-center gap-2 text-sm font-medium">{t("zones.type")} <Info text={t("zones.typeHelp")} /></span>
        <Segmented<ZoneType | "custom">
          label={t("zones.type")}
          className="w-full [&>button]:flex-1"
          value={type ?? "custom"}
          onChange={(v) => v !== "custom" && set(typeLimits(v))}
          options={(["normal", "restricted", "staffed"] as const).map((v) => ({ value: v, label: t(`zones.types.${v}`), icon: TYPE_ICONS[v] }))}
        />
      </div>
      <div className="grid grid-cols-2 gap-3">
        <div className="flex flex-col gap-1">
          <Label htmlFor="zone-min">{t("zones.minPeople")}</Label>
          <Input id="zone-min" inputMode="numeric" value={draft.minPeople} onChange={(e) => set({ minPeople: e.target.value })} />
        </div>
        <div className="flex flex-col gap-1">
          <Label htmlFor="zone-max">{t("zones.maxPeople")}</Label>
          <Input id="zone-max" inputMode="numeric" placeholder={t("zones.noLimit")} value={draft.maxPeople} onChange={(e) => set({ maxPeople: e.target.value })} />
        </div>
      </div>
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
        <p className="text-xs text-soft">{t(`zones.countHelp.${countBy}`)}</p>
        {countBy === "body" ? (
          <div className="flex items-center gap-2">
            <Label htmlFor="zone-overlap" className="flex-1">{t("zones.overlap")}</Label>
            <Input
              id="zone-overlap"
              inputMode="numeric"
              className="w-20 text-right"
              title={tf("zones.overlapRange", { min: Math.round(counting.min * PERCENT), max: Math.round(counting.max * PERCENT) })}
              value={overlap}
              onChange={(e) => set({ overlap: e.target.value })}
            />
            <span className="text-sm text-soft">%</span>
          </div>
        ) : null}
        {!overlapOk(draft, counting) ? (
          <p className="text-xs text-bad-text">{tf("zones.overlapRange", { min: Math.round(counting.min * PERCENT), max: Math.round(counting.max * PERCENT) })}</p>
        ) : null}
      </div>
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
