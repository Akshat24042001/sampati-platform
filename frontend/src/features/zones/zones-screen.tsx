"use client";

import { useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import { Sheet } from "@/components/ui/sheet";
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
import { draftOf, finishShape, MIN_CORNERS, newDraft, nobodyZones, removeCorner, rulesUsingZone, suggestName, zoneChanged, zoneTone, type Draft, type Point, type Zone } from "./editor";
import { rulesHref, zoneParams } from "./links";
import { COUNTING_FALLBACK, deleteZone, saveCounting, saveZone, useCounting, useFeet, usePicture, useZones } from "./queries";
import { ZoneCanvas } from "./zone-canvas";
import { ZoneForm } from "./zone-form";
import { ZoneList } from "./zone-list";

const MANAGE_PERMISSION = "zones.manage";
const PANEL = "rounded-card border border-line bg-card shadow-card";

/** Two steps: mark the area on the picture, then name it. A zone is only an area (D51). */
type Step = "draw" | "details";

interface Flow {
  step: Step;
  draft: Draft;
  /** The shape before "Change shape", so Esc can put it back. Null for a new zone. */
  shapeBefore: Point[] | null;
}

const addFlow = (): Flow => ({ step: "draw", draft: newDraft(), shapeBefore: null });

function useZoneSaves(cameraId: string) {
  const save = useApply((d: Draft) => saveZone(cameraId, d), (d) => tf("zones.saved", { name: d.name.trim() }));
  const remove = useApply((z: Zone) => deleteZone(z.id), (z) => tf("zones.deleted", { name: z.name }));
  return { save, remove };
}

/** After a new watched area is saved: one quiet notice that leads to Rules with the zone filled in. */
function offerRule(router: ReturnType<typeof useRouter>, zone: Zone): void {
  if (zone.ignored) return;
  notify(tf("zones.addRuleFor", { name: zone.name }), "info", { label: t("zones.addRule"), run: () => router.push(rulesHref(zone.id, true)) });
}

/** Why "Draw a new zone" cannot be pressed, or null. */
function addBlocker(pending: boolean, open: boolean, busy: boolean): string | null {
  if (busy) return t("zones.busy");
  if (pending) return t("zones.addBlockedPending");
  return open ? t("zones.addBlockedOpen") : null;
}

function Editor({ cameraId, cameraName, canManage, cameraOn, startAdd }: { cameraId: string; cameraName: string; canManage: boolean; cameraOn: boolean; startAdd: boolean }) {
  const client = useQueryClient();
  const router = useRouter();
  const zones = useZones(cameraId);
  const picture = usePicture(cameraOn ? cameraId : null);
  const feet = useFeet(cameraId);
  const rules = useRules();
  const permitZones = zonesWithPermit(usePermits().data ?? []);
  const pending = usePending();
  const [flow, setFlow] = useState<Flow | null>(() => (startAdd && canManage ? addFlow() : null));
  const [showFeet, setShowFeet] = useState(true);
  const draft = flow?.draft ?? null;
  const counting = useCounting(draft?.id ?? null);
  const { save, remove } = useZoneSaves(cameraId);
  const [countSaving, setCountSaving] = useState(false);
  const saved = zones.data?.zones ?? [];
  const ruleList = rules.data?.rules ?? [];
  const ruleCounts = new Map(saved.map((z) => [z.id, rulesUsingZone(ruleList, z.id).length]));
  const nobody = nobodyZones(ruleList);
  const busy = save.isPending || remove.isPending || countSaving;
  const drawing = flow?.step === "draw";
  const addWhy = addBlocker(pending, flow !== null, busy);

  function open(next: Flow | null): void {
    save.reset();
    remove.reset();
    setFlow(next);
  }
  const setDraft = (d: Draft): void => setFlow((f) => (f ? { ...f, draft: d } : f));

  function cancelDraw(): void {
    if (!flow) return;
    if (flow.shapeBefore === null) open(null);
    else setFlow({ ...flow, step: "details", draft: { ...flow.draft, polygon: flow.shapeBefore } });
  }

  useEffect(() => {
    if (!drawing) return;
    const onKey = (e: KeyboardEvent): void => {
      if (e.key === "Escape") cancelDraw();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  function finish(): void {
    if (!flow) return;
    const polygon = finishShape(flow.draft.polygon);
    if (polygon.length < MIN_CORNERS) return;
    const name = flow.draft.name.trim() || suggestName(t("zones.areaName"), saved.map((z) => z.name));
    setFlow({ ...flow, step: "details", draft: { ...flow.draft, polygon, name } });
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
    if (d.id !== null && !zoneChanged(d, saved.find((z) => z.id === d.id))) {
      if (await saveCount(d.id, d)) notify(tf("zones.saved", { name }), "ok");
      open(null);
      return;
    }
    save.mutate(d, {
      onSuccess: async (out) => {
        await saveCount(out.result.id, d);
        open(null);
        notifyApplied(client, tf("zones.saved", { name }), out.undoTo);
        if (d.id === null) offerRule(router, out.result);
      },
    });
  }

  async function onDelete(z: Zone): Promise<void> {
    const users = rulesUsingZone(ruleList, z.id);
    if (users.length > 0) {
      const go = await confirmAction({
        title: tf("zones.usedTitle", { name: z.name }),
        body: tf("versions.ruleUsesZone", { rule: users.map((r) => r.name).join(", ") }),
        confirm: t("zones.goRules"),
        danger: false,
      });
      if (go) router.push(rulesHref(z.id));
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
    if (canManage && !busy && !drawing) open({ step: "details", draft: draftOf(z), shapeBefore: null });
  };
  const savedOne = draft ? saved.find((z) => z.id === draft.id) : undefined;
  const dirty = draft !== null && (draft.id === null ? draft.polygon.length > 0 : zoneChanged(draft, savedOne));
  const title = draft?.id ? draft.name : t("zones.step2");

  return (
    <div className="flex flex-col gap-4">
      {canManage ? (
        <div className="flex flex-wrap items-center gap-3">
          <Button variant="primary" disabled={addWhy !== null} title={addWhy ?? undefined} onClick={() => open(addFlow())}>
            <Plus className="mr-1 size-4" aria-hidden />
            {t("zones.add")}
          </Button>
          <span className="text-sm text-soft" aria-live="polite">{drawing ? t("zones.drawHint") : (addWhy ?? t("zones.noneSub"))}</span>
        </div>
      ) : null}
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="flex flex-col gap-2 lg:col-span-2">
          {!cameraOn ? <p role="status" className="text-sm">{t("zones.cameraOff")}</p> : null}
          {cameraOn && picture.isError ? <p role="alert" className="text-sm text-bad-text">{t("zones.noPicture")}</p> : null}
          <ZoneCanvas
            pictureUrl={picture.data ?? null}
            pictureLoading={cameraOn && picture.isFetching}
            zones={saved}
            nobody={nobody}
            selectedId={draft?.id ?? null}
            polygon={draft?.polygon ?? []}
            tone={draft ? zoneTone(draft, draft.id !== null && nobody.has(draft.id)) : "normal"}
            drawing={drawing}
            feet={showFeet ? (feet.data ?? []) : []}
            onSelect={select}
            onChange={(polygon) => draft && setDraft({ ...draft, polygon })}
            onFinish={finish}
            onUndo={() => draft && setDraft({ ...draft, polygon: removeCorner(draft.polygon, draft.polygon.length - 1) })}
            onCancel={cancelDraw}
          />
          <div className="flex flex-wrap items-center gap-3 text-sm">
            <label className="flex items-center gap-2 font-medium">
              <Switch checked={showFeet} onChange={setShowFeet} label={t("zones.showFeet")} />
              {t("zones.showFeet")}
            </label>
            <span className="text-soft">{tf("zones.feetNote", { n: feet.data?.length ?? 0 })}</span>
          </div>
          {nobody.size > 0 && saved.some((z) => nobody.has(z.id)) ? <p className="text-sm text-soft">{t("zones.nobodyNote")}</p> : null}
        </div>
        <aside className={PANEL}>
          <div className="border-b border-line px-4 py-3">
            <h2 className="truncate text-[15px] font-semibold">{t("zones.list")}</h2>
          </div>
          <div className="p-4">
            <ZoneList zones={saved} cameraName={cameraName} permitZones={permitZones} ruleCounts={ruleCounts} selectedId={draft?.id ?? null} canManage={canManage} busy={busy || pending} onSelect={select} onDelete={(z) => void onDelete(z)} />
            {saved.length > 0 && canManage ? <p className="mt-3 text-xs text-soft">{t("zones.selectHint")}</p> : null}
          </div>
        </aside>
      </div>
      <Sheet open={flow !== null && !drawing} title={title} description={t("zones.step2Sub")} dirty={dirty} onClose={() => open(null)}>
        {flow?.step === "details" ? (
          <ZoneForm
            draft={flow.draft}
            counting={counting.data ?? COUNTING_FALLBACK}
            saving={busy}
            blocked={pending}
            error={save.error?.message ?? remove.error?.message ?? null}
            onChange={setDraft}
            onSave={() => void onSave(flow.draft)}
            onDelete={() => savedOne && void onDelete(savedOne)}
            onCancel={() => open(null)}
            onChangeShape={() => setFlow({ ...flow, step: "draw", shapeBefore: flow.draft.polygon })}
          />
        ) : null}
      </Sheet>
    </div>
  );
}

export function ZonesScreen() {
  const cameras = useCameras();
  const canManage = useAuth((s) => s.user?.permissions.includes(MANAGE_PERMISSION) ?? false);
  const asked = zoneParams(useSearchParams());
  const [picked, setPicked] = useState<string | null>(null);
  // "Add zone" from a camera opens the panel once, not again after picking another camera.
  const [adding, setAdding] = useState(asked.add);
  const list = cameras.data ?? [];
  const linked = list.find((c) => c.id === asked.camera)?.id;
  const cameraId = picked ?? linked ?? list[0]?.id ?? null;
  const cameraOn = list.find((c) => c.id === cameraId)?.enabled ?? true;
  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        title={t("zones.title")}
        sub={t("zones.sub")}
        actions={
          <Select id="zone-camera" aria-label={t("zones.pickCamera")} className="w-full sm:w-64" value={cameraId ?? ""} onChange={(e) => { setAdding(false); setPicked(e.target.value || null); }}>
            {list.length === 0 ? <option value="">{t("zones.choose")}</option> : null}
            {list.map((c) => (
              <option key={c.id} value={c.id}>{c.name}</option>
            ))}
          </Select>
        }
      />
      <PendingBanner />
      {cameraId ? <Editor key={cameraId} cameraId={cameraId} cameraName={list.find((c) => c.id === cameraId)?.name ?? ""} canManage={canManage} cameraOn={cameraOn} startAdd={adding} /> : <p>{t("zones.pickFirst")}</p>}
    </div>
  );
}
