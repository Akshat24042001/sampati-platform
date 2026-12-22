"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Info } from "@/components/info";
import { Button } from "@/components/ui/button";
import { Camera, Gauge } from "lucide-react";
import { Badge, IconBox, Row, Section } from "@/components/ui/section";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { t, tf } from "@/lib/i18n";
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
  if (setting.isError) return <li role="alert" className="px-4 py-3 sm:px-5">{t("settings.loadFailed")}</li>;
  if (!setting.data) return <li className="px-4 py-3 sm:px-5">{name}</li>;
  const s = setting.data;
  const shown = text ?? String(s.value ?? "");
  const value = Number(shown);
  const valid = shown !== "" && Number.isFinite(value) && value >= (s.minimum ?? 0) && value <= (s.maximum ?? Infinity);
  const changed = value !== s.value;
  return (
    <li>
      <Row
        icon={<span className="hidden sm:flex"><IconBox><Camera className="size-5" aria-hidden /></IconBox></span>}
        title={<>{name} <Info text={s.help} /></>}
        sub={s.minimum !== null && s.maximum !== null ? tf("settings.range", { min: s.minimum, max: s.maximum }) : undefined}
      >
        <Input
          aria-label={`${name}: ${s.label}`}
          className="w-24"
          inputMode="decimal"
          value={shown}
          onChange={(e) => { setText(e.target.value); save.reset(); }}
        />
        <span className="text-sm text-soft">{t("settings.perSecond")}</span>
        {changed && (
          <Button variant="primary" disabled={!valid || save.isPending} onClick={() => save.mutate(value)}>{t("settings.save")}</Button>
        )}
        {save.isSuccess && <span role="status"><Badge tone="ok">{t("settings.saved")}</Badge></span>}
        {save.isError && <span role="alert" className="text-sm text-bad-text">{t("settings.saveFailed")}</span>}
      </Row>
    </li>
  );
}

/** Checks per second for each camera, set by people allowed to edit settings (for example 5 for a demo). */
export function CameraChecks() {
  const canEdit = useAuth((s) => s.user?.permissions.includes(SETTINGS_EDIT) ?? false);
  const cameras = useCameras();
  if (!canEdit) return <p>{t("settings.ownerOnly")}</p>;
  const on = (cameras.data ?? []).filter((c) => c.enabled);
  return (
    <Section flush title={<><Gauge className="size-4" aria-hidden />{t("settings.cameraChecks")} <Info text={t("settings.cameraChecksIntro")} /></>}>
      <ul>{on.map((c) => <CameraRow key={c.id} id={c.id} name={c.name} />)}</ul>
    </Section>
  );
}
