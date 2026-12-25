"use client";

import { useState } from "react";
import { FileCheck, Plus } from "lucide-react";
import { Info } from "@/components/info";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { DataTable, type Column } from "@/components/ui/data-table";
import { Badge, Empty, Section } from "@/components/ui/section";
import { useCameras } from "@/features/cameras/queries";
import { useAllZones } from "@/features/rules/queries";
import { clockOn } from "@/features/today/format";
import { t, tf } from "@/lib/i18n";
import { confirmAction, notify } from "@/lib/notify";
import { useAuth } from "@/stores/auth";
import { endedPermits, openPermits, timeLeft, usedPercent, type Permit } from "./logic";
import { OpenPermitForm } from "./open-form";
import { MANAGE_PERMISSION, useClosePermit, usePermits } from "./queries";

const zoneOf = (p: Permit): string => p.zone_name ?? t("today.problems.unknownZone");

/** One open permit: zone, work, who opened it, since when and how long is left. */
export function PermitCard({ permit, canManage, onClose, now = new Date() }: { permit: Permit; canManage: boolean; onClose: (p: Permit) => void; now?: Date }) {
  const used = usedPercent(permit, now);
  return (
    <article className="flex flex-col gap-2 rounded-card border border-line bg-card p-4 shadow-card">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 className="font-semibold">{zoneOf(permit)}</h3>
          <p className="text-sm">{permit.work}</p>
        </div>
        <Badge tone="ok" dot>{t("permits.status.open")}</Badge>
      </div>
      <p className="text-sm text-soft">{tf("permits.issued", { who: permit.issued_by, time: clockOn(permit.opened_at) })}</p>
      <div className="h-2 overflow-hidden rounded-full bg-line" role="progressbar" aria-label={t("permits.timeUsed")} aria-valuenow={Math.round(used)} aria-valuemin={0} aria-valuemax={100}>
        <div className="h-full bg-forest" style={{ width: `${used}%` }} />
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-sm font-semibold">{timeLeft(permit, now)}</span>
        {canManage ? <Button onClick={() => onClose(permit)}>{t("permits.close")}</Button> : null}
      </div>
    </article>
  );
}

export function PermitsScreen() {
  const canManage = useAuth((s) => s.user?.permissions.includes(MANAGE_PERMISSION) ?? false);
  const cameras = useCameras();
  const zones = useAllZones((cameras.data ?? []).map((c) => c.id));
  const permits = usePermits();
  const close = useClosePermit();
  const [opening, setOpening] = useState(false);
  const all = permits.data ?? [];
  const open = openPermits(all);

  async function onClose(p: Permit): Promise<void> {
    const yes = await confirmAction({ title: tf("permits.closeSure", { zone: zoneOf(p) }), body: t("permits.closeBody"), confirm: t("permits.close") });
    if (!yes) return;
    close.mutate(p.id, {
      onSuccess: () => notify(tf("permits.closed", { zone: zoneOf(p) })),
      onError: (e) => notify(e.message, "error"),
    });
  }

  const columns: Column<Permit>[] = [
    { key: "zone", header: t("permits.zone"), cell: zoneOf, sortValue: zoneOf },
    { key: "work", stack: true, header: t("permits.work"), cell: (p) => p.work },
    { key: "by", header: t("permits.issuedBy"), cell: (p) => p.issued_by, hideOnPhone: true },
    { key: "opened", header: t("permits.openedAt"), cell: (p) => clockOn(p.opened_at), sortValue: (p) => p.opened_at },
    { key: "ended", header: t("permits.endedAt"), cell: (p) => clockOn(p.closed_at ?? p.valid_until) },
    { key: "how", header: t("permits.how"), cell: (p) => (p.status === "closed" ? tf("permits.closedBy", { who: p.closed_by ?? "" }) : t("permits.status.expired")), hideOnPhone: true },
  ];

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        title={t("permits.title")}
        sub={<span className="inline-flex items-center gap-2">{t("permits.sub")} <Info text={t("permits.help")} /></span>}
        actions={
          canManage ? (
            <Button variant="primary" onClick={() => setOpening(true)}>
              <Plus className="mr-1.5 size-4" aria-hidden />
              {t("permits.openNew")}
            </Button>
          ) : null
        }
      />
      {opening ? <OpenPermitForm zones={zones} onDone={() => setOpening(false)} /> : null}
      {permits.isError ? <p role="alert" className="text-bad-text">{permits.error.message}</p> : null}
      <Section title={tf("permits.openCount", { n: open.length })} flush={open.length === 0}>
        {open.length === 0 ? (
          <Empty icon={<FileCheck className="size-8" aria-hidden />} title={t("permits.noneOpen")} sub={t("permits.noneOpenSub")} />
        ) : (
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {open.map((p) => (
              <PermitCard key={p.id} permit={p} canManage={canManage} onClose={(x) => void onClose(x)} />
            ))}
          </div>
        )}
      </Section>
      <DataTable
        title={t("permits.recent")}
        label={t("permits.recent")}
        columns={columns}
        rows={endedPermits(all)}
        rowKey={(p) => p.id}
        loading={permits.isLoading}
        search={(p, q) => `${zoneOf(p)} ${p.work} ${p.issued_by}`.toLowerCase().includes(q)}
        empty={t("permits.noneEnded")}
      />
    </div>
  );
}
