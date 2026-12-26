"use client";

import { Loading } from "@/components/ui/loading";
import { useEffect, useState, type ReactNode } from "react";
import { Camera, ChevronRight, Cpu, Hourglass, Lock, Search, Send, ShieldCheck, Users, type LucideIcon } from "lucide-react";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Empty, Section } from "@/components/ui/section";
import { Switch } from "@/components/ui/switch";
import { t, tf, type TextKey } from "@/lib/i18n";
import { notify } from "@/lib/notify";
import { useAuth } from "@/stores/auth";
import { CameraAlert } from "./camera-alert";
import { CameraChecks, SETTINGS_EDIT } from "./camera-checks";
import { LANGUAGE_KEY, LanguagePicker } from "./language-picker";
import { isChanged, isExpert, sectionGroups, type SectionId } from "./logic";
import { SettingRow } from "./setting-row";
import type { Setting } from "./logic";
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
  const [onlyChanged, setOnlyChanged] = useState(false);
  const [savedKey, setSavedKey] = useState<string | null>(null);
  useEffect(() => {
    if (!savedKey) return;
    const timer = setTimeout(() => setSavedKey(null), SAVED_MS);
    return () => clearTimeout(timer);
  }, [savedKey]);
  const language = list.data?.find((s) => s.key === LANGUAGE_KEY);
  const all = (list.data ?? []).filter((s) => s.key !== LANGUAGE_KEY); // has its own buttons
  const groups = sectionGroups(onlyChanged ? all.filter(isChanged) : all, query);
  const renderRow = (s: Setting) => (
    <SettingRow
      key={`${s.key}:${String(s.value)}:${s.source}`}
      setting={s}
      role={user?.role}
      busy={change.isPending}
      failed={change.isError && change.variables?.key === s.key}
      saved={savedKey === s.key}
      onSave={(value, reason) =>
        change.mutate({ key: s.key, value, reason }, {
          onSuccess: () => { setSavedKey(s.key); notify(tf("common.savedNamed", { name: s.label })); },
          onError: () => notify(t("common.failed"), "error"),
        })
      }
      onReset={(reason) => change.mutate({ key: s.key, reset: true, reason }, {
        onSuccess: () => notify(tf("common.resetNamed", { name: s.label })),
        onError: () => notify(t("common.failed"), "error"),
      })}
    />
  );
  return (
    <>
      <PageHeader title={t("settings.title")} sub={t("settings.sub")} />
      {canEdit && (
        <div className="sticky top-14 z-20 -mx-4 mb-4 flex flex-col gap-2 border-b border-line bg-paper/95 px-4 py-2.5 backdrop-blur md:top-0 md:-mx-8 md:px-8">
          <div className="flex flex-wrap items-center gap-3">
            <div className="relative min-w-0 flex-1 sm:max-w-sm">
              <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-soft" aria-hidden />
              <Input
                type="search"
                aria-label={t("settings.search")}
                placeholder={t("settings.searchPlaceholder")}
                className="min-h-11 pl-9 sm:h-10 sm:min-h-10"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </div>
            <label className="flex items-center gap-2 text-sm font-medium">
              <Switch label={t("settings.onlyChanged")} checked={onlyChanged} onChange={setOnlyChanged} />
              {t("settings.onlyChanged")}
            </label>
          </div>
          <nav aria-label={t("settings.jumpTo")} className="flex gap-1.5 overflow-x-auto [scrollbar-width:none]">
            {groups.map((g) => {
              const Icon = ICON[g.section];
              return (
                <a key={g.section} href={`#set-${g.section}`} className="flex min-h-11 shrink-0 items-center gap-1.5 rounded-full border border-line bg-card px-2.5 py-1 text-xs sm:min-h-0 font-medium text-soft hover:border-line-strong hover:text-ink">
                  <Icon className="size-3.5" aria-hidden />
                  {t(`settings.sections.${g.section}` as TextKey)}
                  <span className="text-soft/70">{g.items.length}</span>
                </a>
              );
            })}
          </nav>
        </div>
      )}
      {canEdit && language && <LanguagePicker value={String(language.value)} />}
      <CameraAlert />
      <CameraChecks />
      {canEdit && list.isPending && <Loading label={t("settings.loading")} className="justify-center" />}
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
      {canEdit && (
        <div className="mt-4 gap-4 xl:columns-2">
          {groups.map((g) => {
            const everyday = g.items.filter((s) => !isExpert(s));
            const expert = g.items.filter(isExpert);
            return (
            <div key={g.section} id={`set-${g.section}`} className="mb-4 break-inside-avoid scroll-mt-32">
              <Section flush title={<SectionTitle id={g.section} />} action={<span className="text-xs text-soft">{tf("settings.count", { count: g.items.length })}</span>}>
                {everyday.map(renderRow)}
                {expert.length > 0 && (
                  <details open={query.trim() !== "" || expert.some(isChanged)} className="group border-t border-line">
                    <summary className="flex min-h-11 cursor-pointer list-none items-center gap-2 px-4 text-sm font-semibold text-soft hover:text-ink">
                      <ChevronRight aria-hidden className="size-4 transition-transform group-open:rotate-90" />
                      {t("settings.expert")}
                      <span className="text-xs font-normal">{tf("settings.expertCount", { count: expert.length })}</span>
                    </summary>
                    {expert.map(renderRow)}
                  </details>
                )}
              </Section>
            </div>
            );
          })}
        </div>
      )}
    </>
  );
}
