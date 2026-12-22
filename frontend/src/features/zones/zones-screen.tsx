"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { Info } from "@/components/info";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { useCameras } from "@/features/cameras/queries";
import { zonesWithPermit } from "@/features/permits/logic";
import { usePermits } from "@/features/permits/queries";
import { useRules } from "@/features/rules/queries";
import { notifyApplied, useApply } from "@/features/versions/apply";
import { PendingBanner, usePending } from "@/features/versions/pending-banner";
import { t, tf } from "@/lib/i18n";
import { confirmAction, notify } from "@/lib/notify";
import { useAuth } from "@/stores/auth";
import { draftOf, finishShape, MIN_CORNERS, newDraft, rulesUsingZone, zoneChanged, zoneTone, type Draft, type Zone } from "./editor";
import { COUNTING_FALLBACK, deleteZone, saveCounting, saveZone, useCounting, useFeet, usePicture, useZones } from "./queries";
import { ZoneCanvas } from "./zone-canvas";
import { ZoneForm } from "./zone-form";
import { ZoneList } from "./zone-list";

const MANAGE_PERMISSION = "zones.manage";
const PANEL = "rounded-card border border-line bg-card shadow-card";

function Editor({ cameraId, canManage, cameraOn }: { cameraId: string; canManage: boolean; cameraOn: boolean }) {
  const client = useQueryClient();
  const router = useRouter();
  const zones = useZones(cameraId);
  const picture = usePicture(cameraOn ? cameraId : null);
  const feet = useFeet(cameraId);
  const rules = useRules();
  const permitZones = zonesWithPermit(usePermits().data ?? []);
  const pending = usePending();
  const [draft, setDraft] = useState<Draft | null>(null);
  const [drawing, setDrawing] = useState(false);
  const [showFeet, setShowFeet] = useState(true);
  const counting = useCounting(draft?.id ?? null);
  const save = useApply((d: Draft) => saveZone(cameraId, d), (d) => tf("zones.saved", { name: d.name.trim() }));
  const remove = useApply((z: Zone) => deleteZone(z.id), (z) => tf("zones.deleted", { name: z.name }));
  const [countSaving, setCountSaving] = useState(false);
  const saved = zones.data?.zones ?? [];
  const busy = save.isPending || remove.isPending || countSaving;

  function open(next: Draft | null, draw = false): void {
    save.reset();
    remove.reset();
    setDraft(next);
    setDrawing(draw);
  }

  useEffect(() => {
    if (draft === null) return;
    const onKey = (e: KeyboardEvent): void => {
      if (e.key === "Escape") open(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  function finish(): void {
    if (!draft) return;
    const polygon = finishShape(draft.polygon);
    setDraft({ ...draft, polygon });
    if (polygon.length >= MIN_CORNERS) setDrawing(false);
  }

  async function saveCount(zoneId: string, d: Draft): Promise<boolean> {
    setCountSaving(true);
    try {
      await saveCounting(zoneId, d, counting.data ?? COUNTING_FALLBACK);
      return true;
    } catch {
      notify(t("zones.countFailed"), "error");
      return false;
    } finally {
      setCountSaving(false);
      void client.invalidateQueries({ queryKey: ["settings"] });
    }
  }

  async function onSave(d: Draft): Promise<void> {
    const name = d.name.trim();
    const before = saved.find((z) => z.id === d.id);
    if (d.id !== null && !zoneChanged(d, before)) {
      if (await saveCount(d.id, d)) notify(tf("zones.saved", { name }), "ok");
      open(null);
      return;
    }
    save.mutate(d, {
      onSuccess: async (out) => {
        await saveCount(out.result.id, d);
        open(null);
        notifyApplied(client, tf("zones.saved", { name }), out.undoTo);
      },
    });
  }

  async function onDelete(z: Zone): Promise<void> {
    const users = rulesUsingZone(rules.data?.rules ?? [], z.id);
    if (users.length > 0) {
      const go = await confirmAction({
        title: tf("zones.usedTitle", { name: z.name }),
        body: tf("versions.ruleUsesZone", { rule: users.map((r) => r.name).join(", ") }),
        confirm: t("zones.goRules"),
        danger: false,
      });
      if (go) router.push("/rules");
      return;
    }
    const yes = await confirmAction({ title: tf("zones.deleteSure", { name: z.name }), body: t("zones.deleteBody"), confirm: t("common.delete") });
    if (!yes) return;
    remove.mutate(z, {
      onSuccess: (out) => {
        open(null);
        notifyApplied(client, tf("zones.deleted", { name: z.name }), out.undoTo);
      },
      onError: (err) => notify(err.message, "error"),
    });
  }

  const select = (z: Zone): void => {
    if (canManage && !busy) open(draftOf(z));
  };

  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <div className="flex flex-col gap-2 lg:col-span-2">
        {!cameraOn ? <p role="status" className="text-sm">{t("zones.cameraOff")}</p> : null}
        {cameraOn && picture.isError ? <p role="alert" className="text-sm text-bad-text">{t("zones.noPicture")}</p> : null}
        <ZoneCanvas
          pictureUrl={picture.data ?? null}
          zones={saved}
          selectedId={draft?.id ?? null}
          polygon={draft?.polygon ?? []}
          tone={draft ? zoneTone({ min_people: Number(draft.minPeople) || 0, max_people: draft.maxPeople.trim() === "" ? null : Number(draft.maxPeople) }) : "normal"}
          drawing={drawing}
          feet={showFeet ? (feet.data ?? []) : []}
          onSelect={select}
          onChange={(polygon) => draft && setDraft({ ...draft, polygon })}
          onFinish={finish}
        />
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <label className="flex items-center gap-2 font-medium">
            <Switch checked={showFeet} onChange={setShowFeet} label={t("zones.showFeet")} />
            {t("zones.showFeet")}
          </label>
          <span className="text-soft">{tf("zones.feetNote", { n: feet.data?.length ?? 0 })}</span>
        </div>
      </div>
      <aside className={PANEL}>
        <div className="flex items-center justify-between gap-2 border-b border-line px-4 py-3">
          <h2 className="truncate text-[15px] font-semibold">
            {draft ? (draft.id === null ? t("zones.newZone") : draft.name || t("zones.newZone")) : t("zones.list")}
          </h2>
          {canManage && draft === null ? (
            <Button variant="primary" className="min-h-9 px-3" disabled={busy || pending} onClick={() => open(newDraft(), true)}>
              <Plus className="mr-1 size-4" aria-hidden />
              {t("zones.add")}
            </Button>
          ) : null}
        </div>
        <div className="p-4">
          {draft ? (
            <ZoneForm
              draft={draft}
              counting={counting.data ?? COUNTING_FALLBACK}
              drawing={drawing}
              saving={busy}
              blocked={pending}
              error={save.error?.message ?? remove.error?.message ?? null}
              onChange={setDraft}
              onSave={() => void onSave(draft)}
              onDelete={() => {
                const z = saved.find((s) => s.id === draft.id);
                if (z) void onDelete(z);
              }}
              onCancel={() => open(null)}
              onFinish={finish}
            />
          ) : (
            <>
              <ZoneList zones={saved} permitZones={permitZones} selectedId={null} canManage={canManage} busy={busy || pending} onSelect={select} onDelete={(z) => void onDelete(z)} />
              {saved.length > 0 && canManage ? <p className="mt-3 text-xs text-soft">{t("zones.selectHint")}</p> : null}
            </>
          )}
        </div>
      </aside>
    </div>
  );
}

export function ZonesScreen() {
  const cameras = useCameras();
  const canManage = useAuth((s) => s.user?.permissions.includes(MANAGE_PERMISSION) ?? false);
  const [picked, setPicked] = useState<string | null>(null);
  const list = cameras.data ?? [];
  const cameraId = picked ?? list[0]?.id ?? null;
  const cameraOn = list.find((c) => c.id === cameraId)?.enabled ?? true;
  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        title={t("zones.title")}
        sub={<span className="inline-flex items-center gap-2">{t("zones.sub")} <Info text={t("zones.typeHelp")} /></span>}
        actions={
          <Select id="zone-camera" aria-label={t("zones.pickCamera")} className="w-full sm:w-64" value={cameraId ?? ""} onChange={(e) => setPicked(e.target.value || null)}>
            {list.length === 0 ? <option value="">{t("zones.choose")}</option> : null}
            {list.map((c) => (
              <option key={c.id} value={c.id}>{c.name}</option>
            ))}
          </Select>
        }
      />
      <PendingBanner />
      {cameraId ? <Editor key={cameraId} cameraId={cameraId} canManage={canManage} cameraOn={cameraOn} /> : <p>{t("zones.pickFirst")}</p>}
    </div>
  );
}
