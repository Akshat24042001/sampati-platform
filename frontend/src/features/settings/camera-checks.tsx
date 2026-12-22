"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Info } from "@/components/info";
import { Button } from "@/components/ui/button";
import { Camera, Check, Gauge } from "lucide-react";
import { Section } from "@/components/ui/section";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { t, tf, type TextKey } from "@/lib/i18n";
import { notify } from "@/lib/notify";
import type { components } from "@/lib/api-types";
import { useCameras } from "@/features/cameras/queries";
import { useAuth } from "@/stores/auth";

type Setting = components["schemas"]["SettingOut"];
export const CHECKS_KEY = "camera.checks_per_second";
export const SETTINGS_EDIT = "settings.edit";

/** Values that can differ per camera. Each shows as one small field in the camera's tile. */
export const PER_CAMERA: { key: string; unit: TextKey }[] = [
  { key: CHECKS_KEY, unit: "settings.perSecond" },
  { key: "still.window_seconds", unit: "settings.unitStillWindow" },
  { key: "still.move_limit", unit: "settings.unitMoveLimit" },
];

async function fetchSetting(key: string, cameraId: string): Promise<Setting> {
  const result = await api<Setting>(`/settings/${key}?camera_id=${cameraId}`);
  if (!result.ok) throw new Error(result.error);
  return result.data;
}

async function saveSetting(key: string, cameraId: string, value: number): Promise<void> {
  const result = await api<unknown>(`/settings/${key}`, {
    method: "PUT",
    body: { level: "camera", target_id: cameraId, value },
  });
  if (!result.ok) throw new Error(result.error);
}

function CameraField({ settingKey, unit, id, name }: { settingKey: string; unit: TextKey; id: string; name: string }) {
  const client = useQueryClient();
  const key = ["settings", settingKey, id];
  const setting = useQuery({ queryKey: key, queryFn: () => fetchSetting(settingKey, id) });
  const [text, setText] = useState<string | null>(null);
  const save = useMutation({
    mutationFn: (value: number) => saveSetting(settingKey, id, value),
    onSuccess: () => {
      notify(tf("common.savedNamed", { name }));
      setText(null);
      return client.invalidateQueries({ queryKey: key });
    },
    onError: () => notify(t("common.failed"), "error"),
  });
  if (setting.isError) return <span role="alert" className="text-xs text-bad-text">{t("settings.loadFailed")}</span>;
  if (!setting.data) return <span className="h-9 text-xs text-soft">{t("settings.loading")}</span>;
  const s = setting.data;
  const shown = text ?? String(s.value ?? "");
  const value = Number(shown);
  const valid = shown !== "" && Number.isFinite(value) && value >= (s.minimum ?? 0) && value <= (s.maximum ?? Infinity);
  const changed = value !== s.value;
  return (
    <div className="flex items-center gap-1.5">
      <Input
        aria-label={`${name}: ${s.label}`}
        title={s.minimum !== null && s.maximum !== null ? tf("settings.range", { min: s.minimum, max: s.maximum }) : undefined}
        className="h-9 min-h-9 w-16 text-right font-mono"
        inputMode="decimal"
        value={shown}
        onChange={(e) => { setText(e.target.value); save.reset(); }}
      />
      <span className="min-w-0 flex-1 text-xs text-soft">{t(unit)}</span>
      {save.isSuccess && !changed && <span role="status" aria-label={t("settings.saved")} className="text-ok"><Check className="size-4" aria-hidden /></span>}
      {changed && (
        <Button variant="primary" className="min-h-9 px-3" disabled={!valid || save.isPending} onClick={() => save.mutate(value)}>{t("settings.save")}</Button>
      )}
    </div>
  );
}

function CameraRow({ id, name }: { id: string; name: string }) {
  return (
    <li className="flex flex-col gap-1.5 rounded-control border border-line p-2.5">
      <div className="flex items-center gap-1.5 text-sm font-medium">
        <Camera className="size-4 shrink-0 text-soft" aria-hidden />
        <span className="min-w-0 truncate">{name}</span>
      </div>
      {PER_CAMERA.map((f) => <CameraField key={f.key} settingKey={f.key} unit={f.unit} id={id} name={name} />)}
    </li>
  );
}

/** Values set per camera: checks per second and how "not moving" is judged (for example a busy floor vs a quiet office). */
export function CameraChecks() {
  const canEdit = useAuth((s) => s.user?.permissions.includes(SETTINGS_EDIT) ?? false);
  const cameras = useCameras();
  if (!canEdit) return <p>{t("settings.ownerOnly")}</p>;
  const on = (cameras.data ?? []).filter((c) => c.enabled);
  return (
    <Section flush title={<><Gauge className="size-4" aria-hidden />{t("settings.cameraChecks")} <Info text={t("settings.cameraChecksIntro")} /></>}>
      <ul className="grid gap-2 p-3 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-5">{on.map((c) => <CameraRow key={c.id} id={c.id} name={c.name} />)}</ul>
    </Section>
  );
}
