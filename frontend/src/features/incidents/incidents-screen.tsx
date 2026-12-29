"use client";

import { Loading } from "@/components/ui/loading";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState, type MouseEvent } from "react";
import { Button } from "@/components/ui/button";
import { CircleCheck, Bell, Search, Siren } from "lucide-react";
import { Info } from "@/components/info";
import { PageHeader } from "@/components/page-header";
import { Card } from "@/components/ui/card";
import { Segmented } from "@/components/ui/segmented";
import { Badge, Empty, IconBox, Section } from "@/components/ui/section";
import { DataTable, type Column } from "@/components/ui/data-table";
import { t, tf, type TextKey } from "@/lib/i18n";
import { notify } from "@/lib/notify";
import { clockOn, explain } from "@/features/today/format";
import { useZoneStates } from "@/features/today/queries";
import type { Incident, ZoneState } from "@/features/today/types";
import { useAuth } from "@/stores/auth";
import { ACT_PERMISSION, available, pagesFor } from "./actions";
import { IncidentDetail } from "./incident-detail";
import { PAGE_SIZE, STATUSES, useAct, useIncident, useIncidentPage, useSnapshot, type Action, type Mark, type Status } from "./queries";

const SEVERITY_TONE = { high: "bad", medium: "warn" } as const;
const STATUS_TONE = { open: "warn", acknowledged: "muted", resolved: "ok" } as const;
/** Wait this long after the last key before searching the server. */
const SEARCH_WAIT_MS = 300;

/** "x5" with a tip: the alert happened again inside the rule's quiet time or cap (D45). */
export function Repeats({ incident }: { incident: Incident }) {
  const n = incident.repeats ?? 0;
  if (n <= 0) return null;
  return (
    <span className="inline-flex items-center gap-1">
      <Badge tone="muted">{tf("incidents.repeats", { n })}</Badge>
      <Info text={tf("incidents.repeatsHelp", { n })} />
    </span>
  );
}

/** Marks an alert found afterwards in saved video, because Sampati was off when it happened (D53). */
export function FoundLate({ incident }: { incident: Incident }) {
  if (!incident.found_late) return null;
  return (
    <span className="inline-flex items-center gap-1">
      <Badge tone="muted">{t("incidents.foundLate")}</Badge>
      <Info text={t("incidents.foundLateHelp")} />
    </span>
  );
}

interface RowProps {
  incident: Incident;
  zones: ZoneState[];
  onOpen: () => void;
  /** Quick buttons on the right. Left out when the person cannot act. */
  canAct?: boolean;
  busy?: boolean;
  onAct?: (action: "acknowledge" | "resolve" | "false_alert") => void;
}

/** One tap to say the alert was wrong, or what it was already marked as. */
function FalseAlarm({ incident, canMark, busy, onMark }: { incident: Incident; canMark: boolean; busy: boolean; onMark: () => void }) {
  if (incident.mark) return <Badge tone="muted">{t(`incidents.mark.${incident.mark as Mark}`)}</Badge>;
  return canMark ? <Button disabled={busy} onClick={onMark}>{t("incidents.mark.false_alert")}</Button> : null;
}

export function IncidentRow({ incident, zones, onOpen, canAct = false, busy = false, onAct }: RowProps) {
  const text = explain(incident, zones);
  const tone = SEVERITY_TONE[incident.severity as keyof typeof SEVERITY_TONE] ?? "muted";
  const Icon = tone === "bad" || tone === "warn" ? Siren : Bell;
  const buttons = available(incident, canAct && onAct !== undefined);
  return (
    <li className="flex flex-wrap items-center gap-3 border-t border-line px-4 py-3 first:border-t-0 sm:flex-nowrap sm:px-5">
      <button type="button" onClick={onOpen} className="flex min-h-11 min-w-0 flex-1 cursor-pointer items-center gap-3 text-left max-sm:basis-full">
        <IconBox tone={tone}><Icon className="size-5" aria-hidden /></IconBox>
        <span className="min-w-0 flex-1">
          <span className="flex items-center gap-2 font-semibold">{text.title} <Repeats incident={incident} /><FoundLate incident={incident} /></span>
          <span className="block text-sm text-soft">{clockOn(incident.opened_at)} · {text.detail}</span>
        </span>
      </button>
      <div className="flex shrink-0 flex-wrap items-center gap-2 max-sm:w-full max-sm:pl-13">
        <Badge tone={STATUS_TONE[incident.status as Status] ?? "muted"} dot>{t(`incidents.status.${incident.status as Status}`)}</Badge>
        {buttons.acknowledge && <Button disabled={busy} onClick={() => onAct?.("acknowledge")}>{t("incidents.acknowledge")}</Button>}
        {buttons.resolve && <Button disabled={busy} onClick={() => onAct?.("resolve")}>{t("incidents.resolve")}</Button>}
        <FalseAlarm incident={incident} canMark={buttons.marks.length > 0} busy={busy} onMark={() => onAct?.("false_alert")} />
      </div>
    </li>
  );
}

const DONE_TEXT: Record<string, TextKey> = {
  acknowledge: "incidents.doneAcknowledge",
  resolve: "incidents.doneResolve",
};

/** Run one change and say plainly how it went. */
function useActWithNotice() {
  const act = useAct();
  function run(id: string, action: Action): void {
    if (act.isPending) return;
    act.mutate({ id, action }, {
      onSuccess: () => {
        const key = DONE_TEXT[action];
        notify(key ? t(key) : tf("incidents.doneMark", { mark: t(`incidents.mark.${action as "real" | "false_alert" | "unsure"}`) }));
      },
      onError: () => notify(t("common.failed"), "error"),
    });
  }
  // Only the alert being saved says "Saving"; the others wait until it is done.
  const savingId = act.isPending ? (act.variables?.id ?? null) : null;
  return { run, pending: act.isPending, savingId, isError: act.isError };
}

function columns(zones: ZoneState[], canAct: boolean, act: ReturnType<typeof useActWithNotice>): Column<Incident>[] {
  const { pending: busy, savingId, run } = act;
  const stop = (e: MouseEvent) => e.stopPropagation();
  return [
    {
      key: "priority",
      header: t("incidents.col.priority"),
      sortValue: (i) => (i.severity === "high" ? 0 : i.severity === "medium" ? 1 : 2),
      cell: (i) => {
        const known = i.severity in SEVERITY_TONE;
        const tone = known ? SEVERITY_TONE[i.severity as keyof typeof SEVERITY_TONE] : "muted";
        const Icon = known ? Siren : Bell;
        return (
          <span className="flex items-center gap-2">
            <IconBox tone={tone}><Icon className="size-5" aria-hidden /></IconBox>
            <Badge tone={tone}>{t(`incidents.severity.${i.severity as "high" | "medium" | "low"}`)}</Badge>
          </span>
        );
      },
    },
    { key: "what", stack: true, header: t("incidents.col.what"), className: "xl:min-w-64", cell: (i) => { const x = explain(i, zones); return <span className="flex flex-col"><span className="flex items-center gap-2 font-semibold">{x.title} <Repeats incident={i} /><FoundLate incident={i} /></span><span className="text-xs text-soft">{x.detail}</span></span>; } },
    { key: "zone", header: t("incidents.col.zone"), hideOnPhone: true, className: "max-xl:hidden", cell: (i) => zoneName(i, zones) },
    { key: "opened", header: t("incidents.col.opened"), sortValue: (i) => Date.parse(i.opened_at), cell: (i) => clockOn(i.opened_at) },
    {
      key: "status", className: "max-lg:hidden",
      header: t("incidents.col.status"),
      sortValue: (i) => i.status,
      cell: (i) => <Badge tone={STATUS_TONE[i.status as Status] ?? "muted"} dot>{t(`incidents.status.${i.status as Status}`)}</Badge>,
    },
    {
      key: "actions",
      header: "",
      className: "whitespace-nowrap text-right",
      cell: (i) => {
        const b = available(i, canAct);
        return (
          <span className="flex flex-wrap justify-end gap-2" onClick={stop}>
            {b.acknowledge && <Button disabled={busy} onClick={() => run(i.id, "acknowledge")}>{savingId === i.id ? t("common.saving") : t("incidents.acknowledge")}</Button>}
            {b.resolve && <Button disabled={busy} onClick={() => run(i.id, "resolve")}>{savingId === i.id ? t("common.saving") : t("incidents.resolve")}</Button>}
            <FalseAlarm incident={i} canMark={b.marks.length > 0} busy={busy} onMark={() => run(i.id, "false_alert")} />
          </span>
        );
      },
    },
  ];
}

function zoneName(i: Incident, zones: ZoneState[]): string {
  return zones.find((z) => z.zone_key === i.subject_id)?.name ?? i.subject_name ?? t("today.problems.unknownZone");
}


/** The alert named in the address is not on this page: still loading, missing, or not reachable. */
function Missing({ query }: { query: ReturnType<typeof useIncident> }) {
  if (query.isPending) return <Loading label={t("incidents.loading")} className="justify-center" />;
  return (
    <div role="alert" className="flex flex-wrap items-center gap-3">
      <span>{query.isError ? t("incidents.error") : t("incidents.notFound")}</span>
      {query.isError && <Button onClick={() => void query.refetch()}>{t("incidents.retry")}</Button>}
    </div>
  );
}

interface PanelProps {
  incident?: Incident;
  query: ReturnType<typeof useIncident>;
  zones: ZoneState[];
  canAct: boolean;
  act: ReturnType<typeof useActWithNotice>;
  onClose: () => void;
}

/** Stays open while an alert is in the address, so it does not blink when the list changes. */
function Panel({ incident, query, zones, canAct, act, onClose }: PanelProps) {
  const snapshot = useSnapshot(incident?.id ?? null);
  const status = snapshot.isPending ? "loading" : snapshot.isError ? "error" : "ready";
  return (
    <IncidentDetail
      incident={incident}
      placeholder={<Missing query={query} />}
      zones={zones}
      canAct={canAct}
      picture={{ status, url: snapshot.data ?? null }}
      busy={incident !== undefined && act.savingId === incident.id}
      failed={act.isError}
      onAct={(action) => incident && act.run(incident.id, action)}
      onClose={onClose}
    />
  );
}

/** The open alert lives in the address (`?id=`), so pop-ups and Telegram can link to it. */
function useOpenId(): [string | null, (id: string | null) => void] {
  const router = useRouter();
  const id = useSearchParams().get("id") || null;
  const setId = (next: string | null): void =>
    router.replace(next ? `/incidents/?id=${encodeURIComponent(next)}` : "/incidents/", { scroll: false });
  return [id, setId];
}

export function IncidentsScreen() {
  const canAct = useAuth((s) => s.user?.permissions.includes(ACT_PERMISSION) ?? false);
  const [status, setStatus] = useState<Status>("open");
  const [page, setPage] = useState(1);
  const [openId, setOpenId] = useOpenId();
  const [typed, setTyped] = useState("");
  const [query, setQuery] = useState("");
  useEffect(() => {
    const timer = setTimeout(() => { setQuery(typed); setPage(1); }, SEARCH_WAIT_MS);
    return () => clearTimeout(timer);
  }, [typed]);
  const act = useActWithNotice();
  const list = useIncidentPage(status, page, query);
  const zones = useZoneStates().data?.zones ?? [];
  const items = list.data?.items ?? [];
  const pages = pagesFor(list.data?.total ?? 0, PAGE_SIZE);
  const listed = items.find((i) => i.id === openId);
  const one = useIncident(listed ? null : openId);
  const opened = listed ?? one.data;
  return (
    <>
      <PageHeader title={t("incidents.title")} sub={t("incidents.sub")} />
      <Segmented
        className="mb-4"
        label={t("incidents.filter")}
        options={STATUSES.map((s) => ({ value: s, label: t(`incidents.status.${s}`) }))}
        value={status}
        onChange={(s) => { setStatus(s); setPage(1); setOpenId(null); }}
      />
      <label className="relative mb-4 flex w-full items-center sm:w-80">
        <span className="sr-only">{t("incidents.searchLabel")}</span>
        <Search aria-hidden className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-soft" />
        <input
          type="search"
          value={typed}
          placeholder={t("incidents.search")}
          onChange={(e) => setTyped(e.target.value)}
          className="h-11 w-full rounded-control border border-line bg-card pl-8 pr-3 text-sm text-ink placeholder:text-soft hover:border-line-strong focus:border-forest focus:outline-none focus-visible:ring-2 focus-visible:ring-short/60"
        />
      </label>
      {list.isPending && <Card><Loading label={t("incidents.loading")} className="justify-center" /></Card>}
      {list.isError && (
        <Card role="alert" className="flex items-center gap-3">
          <span>{t("incidents.error")}</span>
          <Button onClick={() => void list.refetch()}>{t("incidents.retry")}</Button>
        </Card>
      )}
      {list.isSuccess && items.length === 0 && (
        <Section title={t(`incidents.status.${status}`)}>
          <Empty
            icon={<CircleCheck className="size-8" aria-hidden />}
            title={status === "open" ? t("incidents.emptyOpen") : t("incidents.emptyTitle")}
            sub={t("incidents.emptyNext")}
          />
        </Section>
      )}
      {items.length > 0 && (
        <DataTable
          label={t(`incidents.status.${status}`)}
          title={query.trim() ? <>{t(`incidents.status.${status}`)} <span className="text-sm font-normal text-soft">{tf("incidents.found", { count: list.data?.total ?? 0 })}</span></> : t(`incidents.status.${status}`)}
          columns={columns(zones, canAct, act)}
          rows={items}
          rowKey={(i) => i.id}
          pageSize={PAGE_SIZE}
          defaultSort={{ key: "opened", dir: "desc" }}
          onRowClick={(i) => setOpenId(i.id)}
        />
      )}
      {pages > 1 && (
        <div className="mt-3 flex items-center gap-2">
          <Button disabled={page <= 1} onClick={() => setPage(page - 1)}>{t("incidents.prev")}</Button>
          <span>{tf("incidents.page", { page, pages })}</span>
          <Button disabled={page >= pages} onClick={() => setPage(page + 1)}>{t("incidents.next")}</Button>
        </div>
      )}
      {openId && <Panel incident={opened ?? undefined} query={one} zones={zones} canAct={canAct} act={act} onClose={() => setOpenId(null)} />}
    </>
  );
}
