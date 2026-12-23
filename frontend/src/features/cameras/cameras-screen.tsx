"use client";

import { useState } from "react";
import { Plus } from "lucide-react";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { t, tf } from "@/lib/i18n";
import { confirmAction, notify } from "@/lib/notify";
import { useZoneStates } from "@/features/today/queries";
import { useAuth } from "@/stores/auth";
import { CameraList } from "./camera-list";
import { CameraWizard } from "./camera-wizard";
import { cameraHealth } from "./health";
import { useCameras, useDeleteCamera, useSwitchCamera } from "./queries";
import type { Camera } from "./types";

const EDIT_PERMISSION = "cameras.edit";

/** `null` means the list is showing. `{camera: null}` is the add wizard. */
type Editing = { camera: Camera | null } | null;

export function CamerasScreen() {
  const cameras = useCameras();
  const zones = useZoneStates();
  const switcher = useSwitchCamera();
  const remover = useDeleteCamera();
  const canEdit = useAuth((s) => s.user?.permissions.includes(EDIT_PERMISSION) ?? false);
  const canAddZone = useAuth((s) => s.user?.permissions.includes("zones.manage") ?? false);
  const [editing, setEditing] = useState<Editing>(null);
  const [confirmingId, setConfirmingId] = useState<string | null>(null);

  function switchTo(id: string, on: boolean, undoable = true): void {
    const camera = cameras.data?.find((c) => c.id === id);
    if (!camera || switcher.isPending) return;
    setConfirmingId(null);
    switcher.mutate(
      { id, on },
      {
        onSuccess: () => {
          // Undo of "off" switches it back on, so only offer it when the privacy tick was given before.
          const canUndo = undoable && (on || camera.privacy_confirmed_at != null);
          notify(
            tf(on ? "cameras.switchedOn" : "cameras.switchedOff", { name: camera.name }),
            "ok",
            canUndo ? { label: t("common.undo"), run: () => switchTo(id, !on, false) } : undefined,
          );
        },
        onError: () => notify(t("common.failed"), "error"),
      },
    );
  }

  async function askOff(id: string): Promise<void> {
    const camera = cameras.data?.find((c) => c.id === id);
    if (!camera) return;
    const yes = await confirmAction({
      title: tf("cameras.switchOffTitle", { name: camera.name }),
      body: t("cameras.switchOffBody"),
      confirm: t("cameras.switchOffConfirm"),
    });
    if (yes) switchTo(id, false);
  }

  async function askDelete(camera: Camera): Promise<void> {
    const yes = await confirmAction({
      title: tf("cameras.deleteTitle", { name: camera.name }),
      body: t("cameras.deleteBody"),
      confirm: t("common.delete"),
    });
    if (!yes) return;
    remover.mutate(camera.id, {
      onSuccess: () => {
        if (editing?.camera?.id === camera.id) setEditing(null);
        notify(tf("cameras.deleted", { name: camera.name }), "ok");
      },
      onError: (err) => notify(err.message, "error"),
    });
  }

  const zoneList = zones.data?.zones ?? [];
  const health = Object.fromEntries((cameras.data ?? []).map((c) => [c.id, cameraHealth(c, zoneList)]));
  const zoneCounts: Record<string, number> = {};
  for (const z of zoneList) if (z.camera_id) zoneCounts[z.camera_id] = (zoneCounts[z.camera_id] ?? 0) + 1;
  const status = cameras.isPending ? "loading" : cameras.isError ? "error" : "ready";
  return (
    <>
      <PageHeader
        title={t("cameras.title")}
        sub={t("cameras.sub")}
        actions={
          canEdit && !editing ? (
            <Button variant="primary" onClick={() => setEditing({ camera: null })}>
              <Plus className="mr-1.5 size-4" aria-hidden />
              {t("cameras.add")}
            </Button>
          ) : undefined
        }
      />
      {editing && <CameraWizard camera={editing.camera} onDone={() => setEditing(null)} onCancel={() => setEditing(null)} />}
      <CameraList
        status={status}
        cameras={cameras.data ?? []}
        health={health}
        zoneCounts={zoneCounts}
        busyId={switcher.isPending ? switcher.variables?.id : null}
        editingId={editing?.camera?.id ?? null}
        canEdit={canEdit}
        canAddZone={canAddZone}
        confirmingId={confirmingId}
        failed={false}
        onAdd={() => setEditing({ camera: null })}
        onEdit={(camera) => setEditing({ camera })}
        onSwitchOff={(id) => void askOff(id)}
        onAskOn={setConfirmingId}
        onConfirmOn={(id) => switchTo(id, true)}
        onCancelOn={() => setConfirmingId(null)}
        onDelete={(camera) => void askDelete(camera)}
        onRetry={() => void cameras.refetch()}
      />
    </>
  );
}
