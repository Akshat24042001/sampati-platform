"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { Info } from "@/components/info";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import { Sheet } from "@/components/ui/sheet";
import { Switch } from "@/components/ui/switch";
import { useCameras } from "@/features/cameras/queries";
import { zonesWithPermit } from "@/features/permits/logic";
import { usePermits } from "@/features/permits/queries";
import { saveRule, useRules } from "@/features/rules/queries";
import type { RuleBody } from "@/features/rules/sentence";
import { notifyApplied, useApply } from "@/features/versions/apply";
import { PendingBanner, usePending } from "@/features/versions/pending-banner";
import { t, tf } from "@/lib/i18n";
import { confirmAction, notify } from "@/lib/notify";
import { useAuth } from "@/stores/auth";
import { draftOf, finishShape, MIN_CORNERS, newDraft, PEOPLE_PURPOSES, peopleOf, removeCorner, rulesUsingZone, zoneChanged, zoneTone, type Draft, type Point, type Purpose, type Zone } from "./editor";
import { alertRule, canAlert, suggestName, typicalHint } from "./purposes";
import { COUNTING_FALLBACK, deleteZone, saveCounting, saveZoneWithAlert, useCounting, useFeet, usePicture, useTypical, useZones } from "./queries";
import { ZoneCanvas } from "./zone-canvas";
import { PurposePicker, ZoneForm } from "./zone-form";
import { ZoneList } from "./zone-list";

const MANAGE_PERMISSION = "zones.manage";
const PANEL = "rounded-card border border-line bg-card shadow-card";

/** Guided steps: what the area is for, mark it on the picture, then name and alerts. */
type Step = "purpose" | "draw" | "details";

interface Flow {
  step: Step;
  draft: Draft;
  /** The shape before "Change shape", so Esc can put it back. Null for a new zone. */
  shapeBefore: Point[] | null;
  /** "Also alert me". Null for zones that already exist. */
  alert: boolean | null;
}

function useZoneSaves(cameraId: string) {
  const save = useApply((a: { draft: Draft; alert: boolean }) => saveZoneWithAlert(cameraId, a.draft, a.alert), (a) => tf("zones.saved", { name: a.draft.name.trim() }));
  const remove = useApply((z: Zone) => deleteZone(z.id), (z) => tf("zones.deleted", { name: z.name }));
  const addAlert = useApply((rule: RuleBody) => saveRule(null, rule), (rule) => rule.name);
  return { save, remove, addAlert };
}

function Editor({ cameraId, cameraName, canManage, cameraOn }: { cameraId: string; cameraName: string; canManage: boolean; cameraOn: boolean }) {
  const client = useQueryClient();
  const router = useRouter();
  const zones = useZones(cameraId);
  const picture = usePicture(cameraOn ? cameraId : null);
  const feet = useFeet(cameraId);
  const rules = useRules();
  const permitZones = zonesWithPermit(usePermits().data ?? []);
  const pending = usePending();
  const [flow, setFlow] = useState<Flow | null>(null);
  const [showFeet, setShowFeet] = useState(true);
  const draft = flow?.draft ?? null;
  const counting = useCounting(draft?.id ?? null);
  const wantsTypical = flow?.step === "details" && draft !== null && PEOPLE_PURPOSES.includes(draft.purpose);
  const typical = useTypical(wantsTypical ? (draft?.id ?? null) : null);
  const { save, remove, addAlert } = useZoneSaves(cameraId);
  const [countSaving, setCountSaving] = useState(false);
  const saved = zones.data?.zones ?? [];
  const ruleList = rules.data?.rules ?? [];
  const ruleCounts = new Map(saved.map((z) => [z.id, rulesUsingZone(ruleList, z.id).length]));
  const busy = save.isPending || remove.isPending || addAlert.isPending || countSaving;
  const drawing = flow?.step === "draw";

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

  function pickPurpose(purpose: Purpose): void {
    if (!flow) return;
    const d = { ...flow.draft, purpose, people: purpose === flow.draft.purpose ? flow.draft.people : "" };
    const fresh = d.id === null && d.polygon.length === 0;
    setFlow({ ...flow, draft: d, step: fresh ? "draw" : "details" });
  }

  function finish(): void {
    if (!flow) return;
    const polygon = finishShape(flow.draft.polygon);
    if (polygon.length < MIN_CORNERS) return;
    const name = flow.draft.name.trim() || suggestName(flow.draft.purpose, cameraName, saved.map((z) => z.name));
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

  async function onSave(f: Flow): Promise<void> {
    const d = f.draft;
    const name = d.name.trim();
    if (d.id !== null && !zoneChanged(d, saved.find((z) => z.id === d.id))) {
      if (await saveCount(d.id, d)) notify(tf("zones.saved", { name }), "ok");
      open(null);
      return;
    }
    save.mutate({ draft: d, alert: f.alert === true }, {
      onSuccess: async (out) => {
        await saveCount(out.result.id, d);
        open(null);
        notifyApplied(client, tf("zones.saved", { name }), out.undoTo);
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

  function onAddAlert(z: Zone): void {
    const people = Number(peopleOf(z)) || 1;
    const rule = canAlert(z.purpose) ? alertRule(z.purpose, z.id, z.name, people) : null;
    if (rule === null) {
      router.push("/rules");
      return;
    }
    addAlert.mutate(rule, {
      onSuccess: (out) => notifyApplied(client, out.result.name, out.undoTo),
      onError: (err) => notify(err.message, "error"),
    });
  }

  const select = (z: Zone): void => {
    if (canManage && !busy && !drawing) open({ step: "details", draft: draftOf(z), shapeBefore: null, alert: null });
  };
  const savedOne = draft ? saved.find((z) => z.id === draft.id) : undefined;
  const dirty = draft !== null && (draft.id === null ? draft.polygon.length > 0 : zoneChanged(draft, savedOne));
  const title = flow?.step === "purpose" ? t("zones.step1") : draft?.id ? draft.name : t("zones.step3");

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
          tone={draft ? zoneTone(draft) : "normal"}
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
      </div>
      <aside className={PANEL}>
        <div className="flex items-center justify-between gap-2 border-b border-line px-4 py-3">
          <h2 className="truncate text-[15px] font-semibold">{t("zones.list")}</h2>
          {canManage ? (
            <Button variant="primary" className="min-h-9 px-3" disabled={busy || pending || flow !== null} onClick={() => open({ step: "purpose", draft: newDraft(), shapeBefore: null, alert: true })}>
              <Plus className="mr-1 size-4" aria-hidden />
              {t("zones.add")}
            </Button>
          ) : null}
        </div>
        <div className="p-4">
          <ZoneList zones={saved} permitZones={permitZones} ruleCounts={ruleCounts} selectedId={draft?.id ?? null} canManage={canManage} busy={busy || pending} onSelect={select} onDelete={(z) => void onDelete(z)} onAddAlert={onAddAlert} />
          {saved.length > 0 && canManage ? <p className="mt-3 text-xs text-soft">{t("zones.selectHint")}</p> : null}
        </div>
      </aside>
      <Sheet
        open={flow !== null && !drawing}
        title={title}
        description={flow?.step === "purpose" ? t("zones.step1Sub") : t("zones.step3Sub")}
        dirty={dirty}
        onClose={() => (flow?.step === "purpose" && flow.draft.id !== null ? setFlow({ ...flow, step: "details" }) : open(null))}
        wide={flow?.step === "purpose"}
      >
        {flow?.step === "purpose" ? <PurposePicker value={flow.draft.id === null ? null : flow.draft.purpose} onPick={pickPurpose} /> : null}
        {flow?.step === "details" ? (
          <ZoneForm
            draft={flow.draft}
            counting={counting.data ?? COUNTING_FALLBACK}
            saving={busy}
            blocked={pending}
            error={save.error?.message ?? remove.error?.message ?? null}
            hint={wantsTypical && draft?.id ? typicalHint(flow.draft.purpose, typical.data) : null}
            alert={flow.alert}
            onAlert={(on) => setFlow({ ...flow, alert: on })}
            onChange={setDraft}
            onSave={() => void onSave(flow)}
            onDelete={() => savedOne && void onDelete(savedOne)}
            onCancel={() => open(null)}
            onChangeShape={() => setFlow({ ...flow, step: "draw", shapeBefore: flow.draft.polygon })}
            onChangePurpose={() => setFlow({ ...flow, step: "purpose" })}
          />
        ) : null}
      </Sheet>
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
        sub={<span className="inline-flex items-center gap-2">{t("zones.sub")} <Info text={t("zones.purposeHelp")} /></span>}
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
      {cameraId ? <Editor key={cameraId} cameraId={cameraId} cameraName={list.find((c) => c.id === cameraId)?.name ?? ""} canManage={canManage} cameraOn={cameraOn} /> : <p>{t("zones.pickFirst")}</p>}
    </div>
  );
}
