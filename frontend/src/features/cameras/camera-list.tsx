"use client";

import { useState } from "react";
import { Camera, CameraOff, Pencil } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Badge, Empty, IconBox, Row, Section } from "@/components/ui/section";
import { Switch } from "@/components/ui/switch";
import { t, tf } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import type { Health } from "./health";
import { PrivacyBox } from "./privacy-box";
import type { Camera as CameraRecord } from "./types";

type Status = "loading" | "error" | "ready";

/** Asks for the privacy tick before a camera is switched on. */
export function EnableConfirm({ onConfirm, onCancel }: { onConfirm: () => void; onCancel: () => void }) {
  const [checked, setChecked] = useState(false);
  return (
    <div className="mt-2.5 flex flex-col gap-2.5 border-t border-line pt-2.5">
      <PrivacyBox checked={checked} onChange={setChecked} />
      <div className="flex gap-2.5">
        <Button variant="primary" disabled={!checked} onClick={onConfirm}>
          {t("cameras.enable")}
        </Button>
        <Button onClick={onCancel}>{t("cameras.cancel")}</Button>
      </div>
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

interface RowProps {
  camera: CameraRecord;
  health: Health;
  canEdit: boolean;
  confirming: boolean;
  onEdit: () => void;
  onSwitchOff: () => void;
  onAskOn: () => void;
  onConfirmOn: () => void;
  onCancelOn: () => void;
}

function CameraRow({ camera, health, canEdit, confirming, onEdit, onSwitchOff, onAskOn, onConfirmOn, onCancelOn }: RowProps) {
  const isRtsp = camera.source_kind === "rtsp" && canEdit;
  const stream = t(camera.source_kind === "rtsp" ? "cameras.stream.rtsp" : "cameras.stream.file");
  const Icon = camera.enabled ? Camera : CameraOff;
  return (
    <li className="border-t border-line first:border-t-0">
      <Row
        className="border-t-0"
        icon={<IconBox tone={camera.enabled ? "ok" : "muted"}><Icon className="size-5" aria-hidden /></IconBox>}
        title={<span className="text-[15px]">{camera.name}</span>}
        sub={`${t(`cameras.health.${health}`)} · ${stream}`}
      >
        <HealthBadge health={health} />
        {isRtsp && (
          <Button onClick={onEdit}>
            <Pencil className="mr-1.5 size-4" aria-hidden />
            {t("cameras.edit")}
          </Button>
        )}
        {isRtsp && (
          <Switch
            checked={camera.enabled}
            label={tf("cameras.switchLabel", { name: camera.name })}
            onChange={() => (camera.enabled ? onSwitchOff() : onAskOn())}
          />
        )}
      </Row>
      {confirming && (
        <div className="px-4 pb-4 sm:px-5">
          <EnableConfirm onConfirm={onConfirmOn} onCancel={onCancelOn} />
        </div>
      )}
    </li>
  );
}

interface Props {
  status: Status;
  cameras: CameraRecord[];
  /** Camera id to health. A camera missing here shows no dot. */
  health?: Record<string, Health>;
  canEdit: boolean;
  confirmingId: string | null;
  failed: boolean;
  onAdd: () => void;
  onEdit: (camera: CameraRecord) => void;
  onSwitchOff: (id: string) => void;
  onAskOn: (id: string) => void;
  onConfirmOn: (id: string) => void;
  onCancelOn: () => void;
  onRetry: () => void;
}

/** The camera list with loading, error and empty states. */
export function CameraList(p: Props) {
  if (p.status === "loading") return <Card role="status">{t("cameras.loading")}</Card>;
  if (p.status === "error") {
    return (
      <Card role="alert" className="flex items-center gap-3">
        <span>{t("cameras.error")}</span>
        <Button onClick={p.onRetry}>{t("cameras.retry")}</Button>
      </Card>
    );
  }
  return (
    <div className="flex flex-col gap-3">
      {p.failed && (
        <p role="alert" className="rounded-control bg-badbg px-3 py-2 text-bad-text">
          {t("cameras.actionFailed")}
        </p>
      )}
      <Section flush title={<><Camera className="size-4" aria-hidden />{t("cameras.title")}</>}>
        {p.cameras.length === 0 ? (
          <Empty
            icon={<CameraOff className="size-8" aria-hidden />}
            title={t("cameras.emptyTitle")}
            sub={t("cameras.emptyNext")}
            action={p.canEdit ? <Button variant="primary" onClick={p.onAdd}>{t("cameras.add")}</Button> : undefined}
          />
        ) : (
          <ul>
            {p.cameras.map((c) => (
              <CameraRow
                key={c.id}
                camera={c}
                health={p.health?.[c.id] ?? "none"}
                canEdit={p.canEdit}
                confirming={p.confirmingId === c.id}
                onEdit={() => p.onEdit(c)}
                onSwitchOff={() => p.onSwitchOff(c.id)}
                onAskOn={() => p.onAskOn(c.id)}
                onConfirmOn={() => p.onConfirmOn(c.id)}
                onCancelOn={p.onCancelOn}
              />
            ))}
          </ul>
        )}
      </Section>
    </div>
  );
}
