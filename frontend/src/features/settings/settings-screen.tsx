"use client";

import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { t, type TextKey } from "@/lib/i18n";
import { useAuth } from "@/stores/auth";
import { CameraChecks, SETTINGS_EDIT } from "./camera-checks";
import { groupSettings } from "./logic";
import { SettingRow } from "./setting-row";
import { useChangeSetting, useSettings } from "./queries";

export function SettingsScreen() {
  const user = useAuth((s) => s.user);
  const canEdit = user?.permissions.includes(SETTINGS_EDIT) ?? false;
  const list = useSettings();
  const change = useChangeSetting();
  const groups = groupSettings(list.data ?? []);
  return (
    <>
      <h1 className="mb-4 text-[22px] font-semibold tracking-tight md:text-[26px]">{t("settings.title")}</h1>
      <CameraChecks />
      {canEdit && list.isPending && <p role="status">{t("settings.loading")}</p>}
      {canEdit && list.isError && (
        <p role="alert">
          {t("settings.loadFailed")} <Button onClick={() => void list.refetch()}>{t("settings.retry")}</Button>
        </p>
      )}
      {canEdit &&
        groups.map((g) => (
          <Card key={g.area} className="mt-4">
            <h2 className="text-[17px] font-semibold">{t(`settings.areas.${g.area}` as TextKey)}</h2>
            <ul>
              {g.items.map((s) => (
                <SettingRow
                  key={`${s.key}:${String(s.value)}:${s.source}`}
                  setting={s}
                  role={user?.role}
                  busy={change.isPending}
                  failed={change.isError && change.variables?.key === s.key}
                  onSave={(value, reason) => change.mutate({ key: s.key, value, reason })}
                  onReset={(reason) => change.mutate({ key: s.key, reset: true, reason })}
                />
              ))}
            </ul>
          </Card>
        ))}
    </>
  );
}
