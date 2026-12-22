"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { CircleCheck, Bell, Siren } from "lucide-react";
import { PageHeader } from "@/components/page-header";
import { Card } from "@/components/ui/card";
import { Segmented } from "@/components/ui/segmented";
import { Badge, Empty, IconBox, Section } from "@/components/ui/section";
import { t, tf } from "@/lib/i18n";
import { clockOn, explain } from "@/features/today/format";
import { useZoneStates } from "@/features/today/queries";
import type { Incident, ZoneState } from "@/features/today/types";
import { useAuth } from "@/stores/auth";
import { ACT_PERMISSION, available, pagesFor } from "./actions";
import { IncidentDetail } from "./incident-detail";
import { PAGE_SIZE, STATUSES, useAct, useIncidentPage, useSnapshot, type Status } from "./queries";

const SEVERITY_TONE = { high: "bad", medium: "warn" } as const;
const STATUS_TONE = { open: "warn", acknowledged: "muted", resolved: "ok" } as const;

interface RowProps {
  incident: Incident;
  zones: ZoneState[];
  onOpen: () => void;
  /** Quick buttons on the right. Left out when the person cannot act. */
  canAct?: boolean;
  busy?: boolean;
  onAct?: (action: "acknowledge" | "resolve") => void;
}

export function IncidentRow({ incident, zones, onOpen, canAct = false, busy = false, onAct }: RowProps) {
  const text = explain(incident, zones);
  const tone = SEVERITY_TONE[incident.severity as keyof typeof SEVERITY_TONE] ?? "muted";
  const Icon = tone === "bad" || tone === "warn" ? Siren : Bell;
  const buttons = available(incident, canAct && onAct !== undefined);
  return (
    <li className="flex flex-wrap items-center gap-3 border-t border-line px-4 py-3 first:border-t-0 sm:flex-nowrap sm:px-5">
      <button type="button" onClick={onOpen} className="flex min-h-11 min-w-0 flex-1 cursor-pointer items-center gap-3 text-left">
        <IconBox tone={tone}><Icon className="size-5" aria-hidden /></IconBox>
        <span className="min-w-0 flex-1">
          <span className="block font-semibold">{text.title}</span>
          <span className="block text-sm text-soft">{clockOn(incident.opened_at)} · {text.detail}</span>
        </span>
      </button>
      <div className="flex shrink-0 flex-wrap items-center gap-2">
        <Badge tone={STATUS_TONE[incident.status as Status] ?? "muted"} dot>{t(`incidents.status.${incident.status as Status}`)}</Badge>
        {buttons.acknowledge && <Button disabled={busy} onClick={() => onAct?.("acknowledge")}>{t("incidents.acknowledge")}</Button>}
        {buttons.resolve && <Button disabled={busy} onClick={() => onAct?.("resolve")}>{t("incidents.resolve")}</Button>}
      </div>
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
  const canAct = useAuth((s) => s.user?.permissions.includes(ACT_PERMISSION) ?? false);
  const [status, setStatus] = useState<Status>("open");
  const [page, setPage] = useState(1);
  const [openId, setOpenId] = useState<string | null>(null);
  const act = useAct();
  const list = useIncidentPage(status, page);
  const zones = useZoneStates().data?.zones ?? [];
  const items = list.data?.items ?? [];
  const pages = pagesFor(list.data?.total ?? 0, PAGE_SIZE);
  const opened = items.find((i) => i.id === openId);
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
      {list.isPending && <Card role="status">{t("incidents.loading")}</Card>}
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
        <Section flush title={t(`incidents.status.${status}`)}>
          <ul>
            {items.map((i) => (
              <IncidentRow key={i.id} incident={i} zones={zones} onOpen={() => setOpenId(i.id)}
                canAct={canAct} busy={act.isPending} onAct={(action) => act.mutate({ id: i.id, action })} />
            ))}
          </ul>
        </Section>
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
