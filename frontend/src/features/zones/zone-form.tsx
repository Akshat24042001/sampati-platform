"use client";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { t, tf } from "@/lib/i18n";
import { Info } from "@/components/info";
import { canSave, MIN_CORNERS, removeCorner, typeLimits, ZONE_TYPES, zoneType, type Draft } from "./editor";

interface Props {
  draft: Draft;
  saving: boolean;
  error: string | null;
  onChange: (draft: Draft) => void;
  onSave: () => void;
  onDelete: () => void;
  onCancel: () => void;
}

/** Name, limits and corners of the zone being drawn. */
export function ZoneForm({ draft, saving, error, onChange, onSave, onDelete, onCancel }: Props) {
  const set = (patch: Partial<Draft>): void => onChange({ ...draft, ...patch });
  return (
    <form
      className="flex flex-col gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        onSave();
      }}
    >
      <p className="text-sm text-soft">
        {draft.polygon.length < MIN_CORNERS ? tf("zones.needCorners", { n: MIN_CORNERS }) : t("zones.dragHelp")}
      </p>
      <div className="flex flex-col gap-1">
        <Label htmlFor="zone-name">{t("zones.name")}</Label>
        <Input id="zone-name" value={draft.name} onChange={(e) => set({ name: e.target.value })} />
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm">{t("zones.type")}</span>
        {ZONE_TYPES.map((type) => (
          <Button key={type} type="button" variant={zoneType(draft) === type ? "primary" : "default"} onClick={() => set(typeLimits(type))}>
            {t(`zones.types.${type}`)}
          </Button>
        ))}
        <Info text={t("zones.typeHelp")} />
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="flex flex-col gap-1">
          <Label htmlFor="zone-min">{t("zones.minPeople")}</Label>
          <Input id="zone-min" inputMode="numeric" value={draft.minPeople} onChange={(e) => set({ minPeople: e.target.value })} />
        </div>
        <div className="flex flex-col gap-1">
          <Label htmlFor="zone-max">{t("zones.maxPeople")}</Label>
          <Input id="zone-max" inputMode="numeric" value={draft.maxPeople} onChange={(e) => set({ maxPeople: e.target.value })} />
        </div>
      </div>
      {error ? <p role="alert" className="text-sm text-bad">{error}</p> : null}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={!canSave(draft) || saving}>{t("zones.save")}</Button>
        <Button type="button" onClick={() => set({ polygon: removeCorner(draft.polygon, draft.polygon.length - 1) })} disabled={draft.polygon.length === 0}>
          {t("zones.undoCorner")}
        </Button>
        {draft.id !== null ? <Button type="button" onClick={onDelete}>{t("zones.delete")}</Button> : null}
        <Button type="button" onClick={onCancel}>{t("zones.cancel")}</Button>
      </div>
      <p className="text-sm text-soft">{t("zones.draftNote")}</p>
    </form>
  );
}
