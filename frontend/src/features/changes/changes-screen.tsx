"use client";

import { useMemo, useState } from "react";
import { History } from "lucide-react";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Loading } from "@/components/ui/loading";
import { Empty } from "@/components/ui/section";
import { useSettings } from "@/features/settings/queries";
import { usePeople } from "@/features/users/queries";
import { t, tf } from "@/lib/i18n";
import { DetailPanel, TIME } from "./detail-panel";
import { FilterBar } from "./filter-bar";
import { defaultFilter, PAGE_SIZE, sentence, type ChangeFilter, type Entry, type SettingNames } from "./logic";
import { useChanges } from "./queries";

export function ChangeList({ entries, settings, onOpen }: { entries: Entry[]; settings?: SettingNames; onOpen: (entry: Entry) => void }) {
  if (entries.length === 0) {
    return <Empty icon={<History className="size-6" aria-hidden />} title={t("changes.empty")} sub={t("changes.emptySub")} />;
  }
  return (
    <ul>
      {entries.map((entry) => (
        <li key={entry.id} className="border-t border-line first:border-t-0">
          <button type="button" onClick={() => onOpen(entry)} className="block min-h-11 w-full cursor-pointer px-4 py-3 text-left hover:bg-paper sm:px-5">
            <span className="block break-words text-sm font-semibold">{sentence(entry, settings)}</span>
            <span className="block text-xs text-soft">{TIME.format(new Date(entry.created_at))}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}

function Pager({ page, total, onPage }: { page: number; total: number; onPage: (page: number) => void }) {
  const pages = Math.ceil(total / PAGE_SIZE);
  if (pages <= 1) return null;
  return (
    <nav aria-label={tf("common.page", { page, pages })} className="flex items-center justify-between gap-3 border-t border-line px-4 py-2.5 text-sm text-soft sm:px-5">
      <span>{tf("common.page", { page, pages })}</span>
      <span className="flex gap-2">
        <Button type="button" disabled={page <= 1} onClick={() => onPage(page - 1)}>{t("common.prev")}</Button>
        <Button type="button" disabled={page >= pages} onClick={() => onPage(page + 1)}>{t("common.next")}</Button>
      </span>
    </nav>
  );
}

export function ChangesScreen() {
  const [filter, setFilter] = useState<ChangeFilter>(() => defaultFilter(new Date()));
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState<Entry | null>(null);
  const changes = useChanges(filter, page);
  const people = usePeople();
  const list = useSettings().data;
  const settings = useMemo(() => new Map((list ?? []).map((s) => [s.key, s.label])), [list]);

  function change(next: ChangeFilter): void {
    setFilter(next);
    setPage(1);
  }

  return (
    <>
      <PageHeader title={t("changes.title")} sub={t("changes.sub")} />
      <FilterBar filter={filter} people={people.data ?? []} onChange={change} />
      <section className="overflow-hidden rounded-card border border-line bg-card shadow-card">
        {changes.isError ? (
          <div role="alert" className="flex flex-wrap items-center gap-3 p-4 text-sm">
            <p>{t("changes.loadFailed")}</p>
            <Button type="button" onClick={() => void changes.refetch()}>{t("changes.retry")}</Button>
          </div>
        ) : !changes.data ? (
          <Loading label={t("changes.loading")} className="justify-center py-10" />
        ) : (
          <>
            <ChangeList entries={changes.data.items} settings={settings} onOpen={setOpen} />
            <Pager page={page} total={changes.data.total} onPage={setPage} />
          </>
        )}
      </section>
      {open && <DetailPanel entry={open} settings={settings} onClose={() => setOpen(null)} />}
    </>
  );
}
