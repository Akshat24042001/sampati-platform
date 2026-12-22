"use client";

import { useState } from "react";
import { Plus } from "lucide-react";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { t } from "@/lib/i18n";
import { useZoneStates } from "@/features/today/queries";
import { useAuth } from "@/stores/auth";
import { CameraList } from "./camera-list";
import { CameraWizard } from "./camera-wizard";
import { cameraHealth } from "./health";
import { useCameras, useSwitchCamera } from "./queries";
import type { Camera } from "./types";

const EDIT_PERMISSION = "cameras.edit";

/** `null` means the list is showing. `{camera: null}` is the add wizard. */
type Editing = { camera: Camera | null } | null;

export function CamerasScreen() {
  const cameras = useCameras();
  const zones = useZoneStates();
  const switcher = useSwitchCamera();
  const canEdit = useAuth((s) => s.user?.permissions.includes(EDIT_PERMISSION) ?? false);
  const [editing, setEditing] = useState<Editing>(null);
  const [confirmingId, setConfirmingId] = useState<string | null>(null);

  function switchTo(id: string, on: boolean): void {
    setConfirmingId(null);
    switcher.mutate({ id, on });
  }

  const zoneList = zones.data?.zones ?? [];
  const health = Object.fromEntries((cameras.data ?? []).map((c) => [c.id, cameraHealth(c, zoneList)]));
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
      {editing ? (
        <CameraWizard camera={editing.camera} onDone={() => setEditing(null)} onCancel={() => setEditing(null)} />
      ) : (
        <CameraList
          status={status}
          cameras={cameras.data ?? []}
          health={health}
          canEdit={canEdit}
          confirmingId={confirmingId}
          failed={switcher.isError}
          onAdd={() => setEditing({ camera: null })}
          onEdit={(camera) => setEditing({ camera })}
          onSwitchOff={(id) => switchTo(id, false)}
          onAskOn={setConfirmingId}
          onConfirmOn={(id) => switchTo(id, true)}
          onCancelOn={() => setConfirmingId(null)}
          onRetry={() => void cameras.refetch()}
        />
      )}
    </>
  );
}
