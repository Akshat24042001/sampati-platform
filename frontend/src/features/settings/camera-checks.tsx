"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { t } from "@/lib/i18n";
import type { components } from "@/lib/api-types";
import { useCameras } from "@/features/cameras/queries";
import { useAuth } from "@/stores/auth";

type Setting = components["schemas"]["SettingOut"];
export const CHECKS_KEY = "camera.checks_per_second";
export const SETTINGS_EDIT = "settings.edit";

async function fetchSetting(cameraId: string): Promise<Setting> {
  const result = await api<Setting>(`/settings/${CHECKS_KEY}?camera_id=${cameraId}`);
  if (!result.ok) throw new Error(result.error);
  return result.data;
}

async function saveSetting(cameraId: string, value: number): Promise<void> {
  const result = await api<unknown>(`/settings/${CHECKS_KEY}`, {
    method: "PUT",
    body: { level: "camera", target_id: cameraId, value },
  });
  if (!result.ok) throw new Error(result.error);
}

function CameraRow({ id, name }: { id: string; name: string }) {
  const client = useQueryClient();
  const key = ["settings", CHECKS_KEY, id];
  const setting = useQuery({ queryKey: key, queryFn: () => fetchSetting(id) });
  const [text, setText] = useState<string | null>(null);
  const save = useMutation({
    mutationFn: (value: number) => saveSetting(id, value),
    onSuccess: () => client.invalidateQueries({ queryKey: key }),
  });
  if (setting.isError) return <li role="alert">{t("settings.loadFailed")}</li>;
  if (!setting.data) return <li>{name}</li>;
  const s = setting.data;
  const shown = text ?? String(s.value ?? "");
  const value = Number(shown);
  const valid = shown !== "" && Number.isFinite(value) && value >= (s.minimum ?? 0) && value <= (s.maximum ?? Infinity);
  return (
    <li className="flex flex-wrap items-center gap-3 border-t border-line py-2.5">
      <b className="min-w-40 text-[15px]">{name}</b>
      <Input
        aria-label={`${name}: ${s.label}`}
        className="w-24"
        inputMode="decimal"
        value={shown}
        onChange={(e) => { setText(e.target.value); save.reset(); }}
      />
      <span className="text-[13px] text-soft">{t("settings.perSecond")}</span>
      <Button variant="primary" disabled={!valid || save.isPending} onClick={() => save.mutate(value)}>
        {t("settings.save")}
      </Button>
      {save.isSuccess && <span role="status" className="text-[13px]">{t("settings.saved")}</span>}
      {save.isError && <span role="alert" className="text-[13px]">{t("settings.saveFailed")}</span>}
      <details className="basis-full text-[13px] text-soft">
        <summary className="cursor-pointer">{t("settings.help")}</summary>
        <p className="mt-1">{s.help}</p>
      </details>
    </li>
  );
}

/** Checks per second for each camera, set by people allowed to edit settings (for example 5 for a demo). */
export function CameraChecks() {
  const canEdit = useAuth((s) => s.user?.permissions.includes(SETTINGS_EDIT) ?? false);
  const cameras = useCameras();
  if (!canEdit) return <p>{t("settings.ownerOnly")}</p>;
  return (
    <Card>
      <h2 className="text-[17px] font-semibold">{t("settings.cameraChecks")}</h2>
      <p className="mb-2 text-[13px] text-soft">{t("settings.cameraChecksIntro")}</p>
      <ul>{(cameras.data ?? []).map((c) => <CameraRow key={c.id} id={c.id} name={c.name} />)}</ul>
    </Card>
  );
}
