"use client";

import { Loading } from "@/components/ui/loading";
import { useState } from "react";
import Link from "next/link";
import { Camera, CameraOff, Pencil, Plus, Trash } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { DataTable, type Column } from "@/components/ui/data-table";
import { Badge, Empty, IconBox, Section } from "@/components/ui/section";
import { Sheet } from "@/components/ui/sheet";
import { Switch } from "@/components/ui/switch";
import { t, tf } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import type { Health } from "./health";
import { zonesHref } from "@/features/zones/links";
import { PrivacyBox } from "./privacy-box";
import type { Camera as CameraRecord } from "./types";

type Status = "loading" | "error" | "ready";

/** Asks for the privacy tick before a camera is switched on. */
export function EnableConfirm({ onConfirm, onCancel }: { onConfirm: () => void; onCancel: () => void }) {
  const [checked, setChecked] = useState(false);
  return (
    <div className="flex flex-col gap-2.5">
      <PrivacyBox checked={checked} onChange={setChecked} />
      <div className="flex gap-2.5">
        <Button variant="primary" disabled={!checked} title={checked ? undefined : t("cameras.tickFirst")} onClick={onConfirm}>
          {t("cameras.enable")}
        </Button>
        <Button onClick={onCancel}>{t("cameras.cancel")}</Button>
      </div>
      {checked ? null : <p className="text-sm text-soft">{t("cameras.tickFirst")}</p>}
    </div>
  );
}

const DOT: Record<Exclude<Health, "none">, string> = {
  healthy: "bg-ok",
  cantSee: "bg-bad",
  off: "bg-unknown",
};

/** A coloured dot with its word beside it. Nothing for a camera we have no evidence about. */
export function HealthDot({ health }: { health: Health }) {
  if (health === "none") return null;
  return (
    <span className="flex items-center gap-1.5 text-sm">
      <span aria-hidden className={cn("h-2.5 w-2.5 rounded-full", DOT[health])} />
      {t(`cameras.health.${health}`)}
    </span>
  );
}

const BADGE: Record<Health, "ok" | "bad" | "muted"> = {
  healthy: "ok",
  cantSee: "bad",
  off: "muted",
  none: "muted",
};

/** The health as a coloured badge with its word. Colour never stands alone. */
export function HealthBadge({ health }: { health: Health }) {
  return (
    <Badge tone={BADGE[health]} dot>
      {t(`cameras.health.${health}`)}
    </Badge>
  );
}

const HEALTH_ORDER: Record<Health, number> = { cantSee: 0, healthy: 1, off: 2, none: 3 };

interface Props {
  status: Status;
  cameras: CameraRecord[];
  /** Camera id to health. A camera missing here shows no dot. */
  health?: Record<string, Health>;
  /** Camera id to number of zones. The Zones column shows only when this is given. */
  zoneCounts?: Record<string, number>;
  canEdit: boolean;
  /** Given to people who may manage zones: each row gets "Add zone". */
  canAddZone?: boolean;
  confirmingId: string | null;
  /** The camera whose switch is being saved. Its controls wait. */
  busyId?: string | null;
  /** The camera open in the edit panel. Its row is highlighted. */
  editingId?: string | null;
  failed: boolean;
  onAdd: () => void;
  onEdit: (camera: CameraRecord) => void;
  onSwitchOff: (id: string) => void;
  onAskOn: (id: string) => void;
  onConfirmOn: (id: string) => void;
  onCancelOn: () => void;
  onDelete?: (camera: CameraRecord) => void;
  onRetry: () => void;
}

function columns(p: Props): Column<CameraRecord>[] {
  const healthOf = (c: CameraRecord): Health => p.health?.[c.id] ?? "none";
  const cols: Column<CameraRecord>[] = [
    {
      key: "name",
      header: t("cameras.col.camera"),
      sortValue: (c) => c.name,
      cell: (c) => (
        <span className="flex items-center gap-3">
          <IconBox tone={c.enabled ? "ok" : "muted"}>
            {c.enabled ? <Camera className="size-5" aria-hidden /> : <CameraOff className="size-5" aria-hidden />}
          </IconBox>
          <span className="font-semibold">{c.name}</span>
        </span>
      ),
    },
    {
      key: "health",
      header: t("cameras.col.health"),
      sortValue: (c) => HEALTH_ORDER[healthOf(c)],
      cell: (c) => <HealthBadge health={healthOf(c)} />,
    },
  ];
  const counts = p.zoneCounts;
  if (counts) {
    cols.push({ key: "zones", header: t("cameras.col.zones"), sortValue: (c) => counts[c.id] ?? 0, hideOnPhone: true, cell: (c) => (
      <Link href={zonesHref(c.id)} className="font-semibold underline" aria-label={tf("cameras.zonesOf", { n: counts[c.id] ?? 0, name: c.name })}>
        {counts[c.id] ?? 0}
      </Link>
    ) });
  }
  cols.push({
    key: "stream",
    header: t("cameras.col.stream"),
    hideOnPhone: true,
    cell: (c) => <span className="text-soft">{t(c.source_kind === "rtsp" ? "cameras.stream.rtsp" : "cameras.stream.file")}</span>,
  });
  if (p.canAddZone) {
    cols.push({
      key: "addZone",
      header: "",
      className: "w-px whitespace-nowrap text-right",
      cell: (c) => (
        <Link href={zonesHref(c.id, true)} className="inline-flex min-h-11 items-center gap-1.5 text-sm font-semibold underline">
          <Plus className="size-4" aria-hidden />
          {t("cameras.addZone")}
        </Link>
      ),
    });
  }
  if (p.canEdit) {
    cols.push({
      key: "on",
      header: t("cameras.col.on"),
      cell: (c) =>
        c.source_kind === "rtsp" ? (
          <Switch
            checked={c.enabled}
            disabled={p.busyId === c.id}
            label={tf("cameras.switchLabel", { name: c.name })}
            onChange={() => (c.enabled ? p.onSwitchOff(c.id) : p.onAskOn(c.id))}
          />
        ) : null,
    });
    cols.push({
      key: "actions",
      header: "",
      className: "w-px whitespace-nowrap text-right",
      cell: (c) => (
        <span className="inline-flex gap-2">
          {c.source_kind === "rtsp" ? (
            <Button aria-label={t("cameras.edit")} onClick={() => p.onEdit(c)}>
              <Pencil className="mr-1.5 size-4" aria-hidden />
              {t("cameras.edit")}
            </Button>
          ) : null}
          <Button aria-label={tf("cameras.deleteNamed", { name: c.name })} onClick={() => p.onDelete?.(c)}>
            <Trash className="size-4 text-bad" aria-hidden />
          </Button>
        </span>
      ),
    });
  }
  return cols;
}

/** The camera table with loading, error and empty states. */
export function CameraList(p: Props) {
  if (p.status === "loading") return <Card><Loading label={t("cameras.loading")} className="justify-center" /></Card>;
  if (p.status === "error") {
    return (
      <Card role="alert" className="flex items-center gap-3">
        <span>{t("cameras.error")}</span>
        <Button onClick={p.onRetry}>{t("cameras.retry")}</Button>
      </Card>
    );
  }
  const confirming = p.cameras.find((c) => c.id === p.confirmingId);
  return (
    <div className="flex flex-col gap-3">
      {p.failed && (
        <p role="alert" className="rounded-control bg-badbg px-3 py-2 text-bad-text">
          {t("cameras.actionFailed")}
        </p>
      )}
      {confirming && (
        <Sheet open title={tf("cameras.confirmOnTitle", { name: confirming.name })} onClose={p.onCancelOn}>
          <EnableConfirm onConfirm={() => p.onConfirmOn(confirming.id)} onCancel={p.onCancelOn} />
        </Sheet>
      )}
      {p.cameras.length === 0 ? (
        <Section flush title={<><Camera className="size-4" aria-hidden />{t("cameras.title")}</>}>
          <Empty
            icon={<CameraOff className="size-8" aria-hidden />}
            title={t("cameras.emptyTitle")}
            sub={t("cameras.emptyNext")}
            action={p.canEdit ? <Button variant="primary" onClick={p.onAdd}>{t("cameras.add")}</Button> : undefined}
          />
        </Section>
      ) : (
        <DataTable
          label={t("cameras.title")}
          title={<><Camera className="size-4" aria-hidden />{t("cameras.title")}</>}
          columns={columns(p)}
          rows={p.cameras}
          rowKey={(c) => c.id}
          rowClassName={(c) => (c.id === p.editingId ? "bg-okbg/50" : undefined)}
          search={(c, q) => c.name.toLowerCase().includes(q)}
          defaultSort={{ key: "name", dir: "asc" }}
        />
      )}
    </div>
  );
}
