"use client";

import { useEffect, useState, type ReactNode } from "react";
import { useSearchParams } from "next/navigation";
import { ChevronRight, Search } from "lucide-react";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Loading } from "@/components/ui/loading";
import { Empty, Section } from "@/components/ui/section";
import { Switch } from "@/components/ui/switch";
import { t, tf } from "@/lib/i18n";
import { notify } from "@/lib/notify";
import { useAuth } from "@/stores/auth";
import { ALERT_APP_KEYS, AlertApps } from "./alert-apps";
import { CameraAlert } from "./camera-alert";
import { CameraChecks, SETTINGS_EDIT } from "./camera-checks";
import { LANGUAGE_KEY, LanguagePicker } from "./language-picker";
import { isChanged, isExpert, sectionGroups, tabOf, tabsWith, type SectionGroup, type Setting, type TabId } from "./logic";
import { SettingRow } from "./setting-row";
import { PANEL_ID, SettingsTabs, TAB_ICON, tabName } from "./settings-tabs";
import { useChangeSetting, useSettings } from "./queries";

const SAVED_MS = 3000;
/** Settings with their own buttons at the top of a tab, so they are not in the lists. */
const OWN_CARD = new Set<string>([LANGUAGE_KEY, ...Object.values(ALERT_APP_KEYS)]);

/** One group of settings. The rarely needed ones stay folded away until asked for or searched. */
function Group({ group, open, row }: { group: SectionGroup; open: boolean; row: (s: Setting) => ReactNode }) {
  const Icon = TAB_ICON[group.section];
  const everyday = group.items.filter((s) => !isExpert(s));
  const expert = group.items.filter(isExpert);
  return (
    <Section flush title={<><Icon className="size-4 text-soft" aria-hidden />{tabName(group.section)}</>} action={<span className="text-xs text-soft">{tf("settings.count", { count: group.items.length })}</span>}>
      {everyday.map(row)}
      {expert.length > 0 && (
        <details open={open} className="group border-t border-line first:border-t-0">
          <summary className="flex min-h-11 cursor-pointer list-none items-center gap-2 px-4 text-sm font-semibold text-soft hover:text-ink">
            <ChevronRight aria-hidden className="size-4 transition-transform group-open:rotate-90" />
            {t("settings.expert")}
            <span className="text-xs font-normal">{tf("settings.expertCount", { count: expert.length })}</span>
          </summary>
          {expert.map(row)}
        </details>
      )}
    </Section>
  );
}

function Finder({ query, onQuery, onlyChanged, onOnlyChanged }: { query: string; onQuery: (q: string) => void; onlyChanged: boolean; onOnlyChanged: (on: boolean) => void }) {
  return (
    <div className="mb-4 flex flex-wrap items-center gap-3">
      <div className="relative min-w-0 flex-1 sm:max-w-sm">
        <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-soft" aria-hidden />
        <Input type="search" aria-label={t("settings.search")} placeholder={t("settings.searchPlaceholder")} className="min-h-11 pl-9 sm:h-10 sm:min-h-10" value={query} onChange={(e) => onQuery(e.target.value)} />
      </div>
      <label className="flex items-center gap-2 text-sm font-medium">
        <Switch label={t("settings.onlyChanged")} checked={onlyChanged} onChange={onOnlyChanged} />
        {t("settings.onlyChanged")}
      </label>
    </div>
  );
}

/** The cards with their own buttons that belong to a tab, above its list. */
function TabCards({ tab, language, technical }: { tab: TabId; language: Setting | undefined; technical: boolean }) {
  if (tab === "general") return language ? <LanguagePicker value={String(language.value)} /> : null;
  if (tab === "alerts") return <><AlertApps /><CameraAlert /></>;
  if (tab === "cameras" && technical) return <CameraChecks />;
  return null;
}

function useSavedMark(): [string | null, (key: string) => void] {
  const [savedKey, setSavedKey] = useState<string | null>(null);
  useEffect(() => {
    if (!savedKey) return;
    const timer = setTimeout(() => setSavedKey(null), SAVED_MS);
    return () => clearTimeout(timer);
  }, [savedKey]);
  return [savedKey, setSavedKey];
}

function Editor() {
  const role = useAuth((s) => s.user?.role);
  const technical = useAuth((s) => s.user?.technical ?? false);
  const list = useSettings();
  const change = useChangeSetting();
  const tab = tabOf(useSearchParams().get("tab"));
  const [query, setQuery] = useState("");
  const [onlyChanged, setOnlyChanged] = useState(false);
  const [savedKey, setSavedKey] = useSavedMark();
  // A search, or "only changed", looks through every tab at once.
  const looking = query.trim() !== "" || onlyChanged;
  const pick = (next: TabId) => {
    setQuery("");
    setOnlyChanged(false);
    window.history.replaceState(null, "", `?tab=${next}`);
  };
  const listed = (list.data ?? []).filter((s) => !OWN_CARD.has(s.key));
  const tabs = tabsWith(listed, technical);
  const found = sectionGroups(onlyChanged ? listed.filter(isChanged) : listed, query);
  const groups = looking ? found : found.filter((g) => g.section === tab);
  const row = (s: Setting) => (
    <SettingRow
      key={`${s.key}:${String(s.value)}:${s.source}`}
      setting={s}
      role={role}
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
      <Finder query={query} onQuery={setQuery} onlyChanged={onlyChanged} onOnlyChanged={setOnlyChanged} />
      <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:gap-6">
        <SettingsTabs tabs={tabs} active={looking ? null : tab} onPick={pick} />
        <div id={PANEL_ID} role="tabpanel" aria-label={looking ? t("settings.results") : tabName(tab)} className="flex min-w-0 max-w-3xl flex-1 flex-col gap-4">
          {looking && <h2 className="text-sm font-semibold text-soft">{t("settings.results")}</h2>}
          {!looking && <TabCards tab={tab} language={list.data?.find((s) => s.key === LANGUAGE_KEY)} technical={technical} />}
          {list.isPending && <Loading label={t("settings.loading")} className="justify-center" />}
          {list.isError && (
            <p role="alert">{t("settings.loadFailed")} <Button onClick={() => void list.refetch()}>{t("settings.retry")}</Button></p>
          )}
          {groups.map((g) => <Group key={`${g.section}:${looking}`} group={g} open={looking} row={row} />)}
          {looking && list.isSuccess && groups.length === 0 && (
            <Section title={t("settings.title")}><Empty icon={<Search className="size-8" aria-hidden />} title={t("settings.noMatch")} /></Section>
          )}
        </div>
      </div>
    </>
  );
}

export function SettingsScreen() {
  const canEdit = useAuth((s) => s.user?.permissions.includes(SETTINGS_EDIT) ?? false);
  return (
    <>
      <PageHeader title={t("settings.title")} sub={t("settings.sub")} />
      {canEdit ? <Editor /> : <CameraAlert />}
    </>
  );
}
