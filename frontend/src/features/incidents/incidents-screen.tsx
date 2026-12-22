"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { t, tf } from "@/lib/i18n";
import { clockOn, explain } from "@/features/today/format";
import { useLive, useZoneStates } from "@/features/today/queries";
import type { Incident, ZoneState } from "@/features/today/types";
import { useAuth } from "@/stores/auth";
import { ACT_PERMISSION, pagesFor } from "./actions";
import { IncidentDetail } from "./incident-detail";
import { PAGE_SIZE, STATUSES, useAct, useIncidentPage, useSnapshot, type Status } from "./queries";

export function IncidentRow({ incident, zones, onOpen }: { incident: Incident; zones: ZoneState[]; onOpen: () => void }) {
  const text = explain(incident, zones);
  const zone = zones.find((z) => z.zone_key === incident.subject_id)?.name ?? t("today.problems.unknownZone");
  return (
    <li>
      <button
        type="button"
        onClick={onOpen}
        className="grid min-h-11 w-full cursor-pointer grid-cols-[auto_1fr] items-center gap-x-3 gap-y-1 sm:grid-cols-[4rem_10rem_1fr_auto] border-b border-line px-4 py-3 text-left last:border-b-0"
      >
        <span>{clockOn(incident.opened_at)}</span>
        <span className="font-semibold">{zone}</span>
        <span className="col-span-2 text-sm text-soft sm:col-span-1">{text.detail}</span>
        <span className="text-sm font-semibold">{t(`incidents.status.${incident.status as Status}`)}</span>
      </button>
    </li>
  );
}

function Detail({ incident, zones, canAct, onClose }: { incident: Incident; zones: ZoneState[]; canAct: boolean; onClose: () => void }) {
  const snapshot = useSnapshot(incident.id);
  const act = useAct();
  const status = snapshot.isPending ? "loading" : snapshot.isError ? "error" : "ready";
  return (
    <IncidentDetail
      incident={incident}
      zones={zones}
      canAct={canAct}
      picture={{ status, url: snapshot.data ?? null }}
      busy={act.isPending}
      failed={act.isError}
      onAct={(action) => act.mutate({ id: incident.id, action })}
      onClose={onClose}
    />
  );
}

export function IncidentsScreen() {
  useLive();
  const canAct = useAuth((s) => s.user?.permissions.includes(ACT_PERMISSION) ?? false);
  const [status, setStatus] = useState<Status>("open");
  const [page, setPage] = useState(1);
  const [openId, setOpenId] = useState<string | null>(null);
  const list = useIncidentPage(status, page);
  const zones = useZoneStates().data?.zones ?? [];
  const items = list.data?.items ?? [];
  const pages = pagesFor(list.data?.total ?? 0, PAGE_SIZE);
  const opened = items.find((i) => i.id === openId);
  return (
    <>
      <h1 className="mb-3.5 text-[25px] font-semibold tracking-tight">{t("incidents.title")}</h1>
      <div role="group" aria-label={t("incidents.filter")} className="mb-3 flex flex-wrap gap-2">
        {STATUSES.map((s) => (
          <Button key={s} variant={s === status ? "primary" : "default"} aria-pressed={s === status} onClick={() => { setStatus(s); setPage(1); setOpenId(null); }}>
            {t(`incidents.status.${s}`)}
          </Button>
        ))}
      </div>
      {list.isPending && <Card role="status">{t("incidents.loading")}</Card>}
      {list.isError && (
        <Card role="alert" className="flex items-center gap-3">
          <span>{t("incidents.error")}</span>
          <Button onClick={() => void list.refetch()}>{t("incidents.retry")}</Button>
        </Card>
      )}
      {list.isSuccess && items.length === 0 && <Card>{t("incidents.empty")}</Card>}
      {items.length > 0 && (
        <Card className="p-0">
          <ul>{items.map((i) => <IncidentRow key={i.id} incident={i} zones={zones} onOpen={() => setOpenId(i.id)} />)}</ul>
        </Card>
      )}
      {pages > 1 && (
        <div className="mt-3 flex items-center gap-2">
          <Button disabled={page <= 1} onClick={() => setPage(page - 1)}>{t("incidents.prev")}</Button>
          <span>{tf("incidents.page", { page, pages })}</span>
          <Button disabled={page >= pages} onClick={() => setPage(page + 1)}>{t("incidents.next")}</Button>
        </div>
      )}
      {opened && <Detail key={opened.id} incident={opened} zones={zones} canAct={canAct} onClose={() => setOpenId(null)} />}
    </>
  );
}
