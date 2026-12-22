"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { useCameras } from "@/features/cameras/queries";
import { DraftBar } from "@/features/rules/draft-bar";
import { t, tf } from "@/lib/i18n";
import { useAuth } from "@/stores/auth";
import { draftOf, newDraft, type Draft } from "./editor";
import { useDeleteZone, useFeet, usePicture, useSaveZone, useZones } from "./queries";
import { ZoneCanvas } from "./zone-canvas";
import { ZoneForm } from "./zone-form";

const MANAGE_PERMISSION = "zones.manage";

function Editor({ cameraId, canManage, cameraOn }: { cameraId: string; canManage: boolean; cameraOn: boolean }) {
  const zones = useZones(cameraId);
  const picture = usePicture(cameraOn ? cameraId : null);
  const feet = useFeet(cameraId);
  const save = useSaveZone(cameraId);
  const remove = useDeleteZone(cameraId);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [error, setError] = useState<string | null>(null);

  const saved = zones.data?.zones ?? [];
  const failure = error ?? (save.error?.message ?? remove.error?.message ?? null);

  function edit(next: Draft | null): void {
    setError(null);
    save.reset();
    remove.reset();
    setDraft(next);
  }

  return (
    <div className="grid gap-4 lg:grid-cols-[2fr_1fr]">
      <div className="flex flex-col gap-2">
        {!cameraOn ? <p role="status" className="text-sm">{t("zones.cameraOff")}</p> : null}
        {cameraOn && picture.isError ? <p role="alert" className="text-sm text-bad">{t("zones.noPicture")}</p> : null}
        <ZoneCanvas
          pictureUrl={picture.data ?? null}
          polygon={draft?.polygon ?? []}
          others={saved.filter((z) => z.id !== draft?.id).map((z) => z.polygon)}
          feet={feet.data ?? []}
          onChange={(polygon) => draft && setDraft({ ...draft, polygon })}
        />
        <p className="text-sm text-soft">{tf("zones.feetNote", { n: feet.data?.length ?? 0 })}</p>
      </div>
      <div className="flex flex-col gap-3">
        {zones.data ? (
          <p className="text-sm">{zones.data.is_draft ? tf("zones.inDraft", { n: zones.data.version ?? 0 }) : t("zones.published")}</p>
        ) : null}
        <ul className="flex flex-col gap-1">
          {saved.map((z) => (
            <li key={z.id}>
              <Button onClick={() => edit(draftOf(z))} disabled={!canManage}>{z.name}</Button>
            </li>
          ))}
        </ul>
        {canManage && draft === null ? <Button onClick={() => edit(newDraft())}>{t("zones.add")}</Button> : null}
        {draft ? (
          <ZoneForm
            draft={draft}
            saving={save.isPending}
            error={failure}
            onChange={setDraft}
            onSave={() => save.mutate(draft, { onSuccess: () => edit(null) })}
            onDelete={() => draft.id && remove.mutate(draft.id, { onSuccess: () => edit(null) })}
            onCancel={() => edit(null)}
          />
        ) : null}
      </div>
    </div>
  );
}

export function ZonesScreen() {
  const cameras = useCameras();
  const canManage = useAuth((s) => s.user?.permissions.includes(MANAGE_PERMISSION) ?? false);
  const [cameraId, setCameraId] = useState<string | null>(null);
  const cameraOn = cameras.data?.find((c) => c.id === cameraId)?.enabled ?? true;
  return (
    <>
      <h1 className="mb-4 text-[22px] font-semibold tracking-tight md:text-[26px]">{t("zones.title")}</h1>
      <div className="mb-3">
        <DraftBar />
      </div>
      <div className="mb-3 flex flex-col gap-1">
        <label htmlFor="zone-camera" className="text-sm font-medium">{t("zones.pickCamera")}</label>
        <select
          id="zone-camera"
          className="min-h-11 max-w-xs rounded-control border border-line bg-card px-2 text-sm"
          value={cameraId ?? ""}
          onChange={(e) => setCameraId(e.target.value || null)}
        >
          <option value="">{t("zones.choose")}</option>
          {(cameras.data ?? []).map((c) => (
            <option key={c.id} value={c.id}>{c.name}</option>
          ))}
        </select>
      </div>
      {cameraId ? <Editor key={cameraId} cameraId={cameraId} canManage={canManage} cameraOn={cameraOn} /> : <p>{t("zones.pickFirst")}</p>}
    </>
  );
}
