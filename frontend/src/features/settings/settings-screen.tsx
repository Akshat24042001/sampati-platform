"use client";

import { useEffect, useState, type ReactNode } from "react";
import { Camera, Cpu, Hourglass, Lock, Search, Send, ShieldCheck, Users, type LucideIcon } from "lucide-react";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Empty, Section } from "@/components/ui/section";
import { t, type TextKey } from "@/lib/i18n";
import { useAuth } from "@/stores/auth";
import { CameraChecks, SETTINGS_EDIT } from "./camera-checks";
import { sectionGroups, type SectionId } from "./logic";
import { SettingRow } from "./setting-row";
import { useChangeSetting, useSettings } from "./queries";

const SAVED_MS = 3000;

const ICON: Record<SectionId, LucideIcon> = {
  cameras: Camera,
  counting: Users,
  still: Hourglass,
  alerts: Send,
  ppe: ShieldCheck,
  privacy: Lock,
  system: Cpu,
};

function SectionTitle({ id }: { id: SectionId }): ReactNode {
  const Icon = ICON[id];
  return (
    <>
      <Icon className="size-4 text-soft" aria-hidden />
      {t(`settings.sections.${id}` as TextKey)}
    </>
  );
}

export function SettingsScreen() {
  const user = useAuth((s) => s.user);
  const canEdit = user?.permissions.includes(SETTINGS_EDIT) ?? false;
  const list = useSettings();
  const change = useChangeSetting();
  const [query, setQuery] = useState("");
  const [savedKey, setSavedKey] = useState<string | null>(null);
  useEffect(() => {
    if (!savedKey) return;
    const timer = setTimeout(() => setSavedKey(null), SAVED_MS);
    return () => clearTimeout(timer);
  }, [savedKey]);
  const groups = sectionGroups(list.data ?? [], query);
  return (
    <>
      <PageHeader title={t("settings.title")} sub={t("settings.sub")} />
      {canEdit && (
        <div className="relative mb-4 max-w-md">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-soft" aria-hidden />
          <Input
            type="search"
            aria-label={t("settings.search")}
            placeholder={t("settings.searchPlaceholder")}
            className="pl-9"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
      )}
      <div className="flex flex-col gap-4">
        <CameraChecks />
        {canEdit && list.isPending && <p role="status">{t("settings.loading")}</p>}
        {canEdit && list.isError && (
          <p role="alert">
            {t("settings.loadFailed")} <Button onClick={() => void list.refetch()}>{t("settings.retry")}</Button>
          </p>
        )}
        {canEdit && list.isSuccess && groups.length === 0 && (
          <Section title={t("settings.title")}>
            <Empty icon={<Search className="size-8" aria-hidden />} title={t("settings.noMatch")} />
          </Section>
        )}
        {canEdit &&
          groups.map((g) => (
            <Section key={g.section} flush title={<SectionTitle id={g.section} />}>
              <div>
                {g.items.map((s) => (
                  <SettingRow
                    key={`${s.key}:${String(s.value)}:${s.source}`}
                    setting={s}
                    role={user?.role}
                    busy={change.isPending}
                    failed={change.isError && change.variables?.key === s.key}
                    saved={savedKey === s.key}
                    onSave={(value, reason) =>
                      change.mutate({ key: s.key, value, reason }, { onSuccess: () => setSavedKey(s.key) })
                    }
                    onReset={(reason) => change.mutate({ key: s.key, reset: true, reason })}
                  />
                ))}
              </div>
            </Section>
          ))}
      </div>
    </>
  );
}
