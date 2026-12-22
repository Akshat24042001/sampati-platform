"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { t } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import type { Health } from "./health";
import { PrivacyBox } from "./privacy-box";
import type { Camera } from "./types";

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
    <span className="flex items-center gap-1.5 text-[13px]">
      <span aria-hidden className={cn("h-2.5 w-2.5 rounded-full", DOT[health])} />
      {t(`cameras.health.${health}`)}
    </span>
  );
}

interface RowProps {
  camera: Camera;
  health: Health;
  canEdit: boolean;
  confirming: boolean;
  onEdit: () => void;
  onSwitchOff: () => void;
  onAskOn: () => void;
  onConfirmOn: () => void;
  onCancelOn: () => void;
}

function Row({ camera, health, canEdit, confirming, onEdit, onSwitchOff, onAskOn, onConfirmOn, onCancelOn }: RowProps) {
  const isRtsp = camera.source_kind === "rtsp" && canEdit;
  return (
    <li className="rounded-card border border-line bg-card p-3.5">
      <div className="flex flex-wrap items-center gap-3">
        <b className="text-[15px]">{camera.name}</b>
        <span
          className={cn(
            "rounded-control px-2 py-0.5 text-xs font-semibold",
            camera.enabled ? "bg-okbg text-ok-text" : "bg-line text-soft",
          )}
        >
          {camera.enabled ? t("cameras.on") : t("cameras.off")}
        </span>
        <HealthDot health={health} />
        {!isRtsp && <span className="text-[13px] text-soft">{t("cameras.fileCamera")}</span>}
        <span className="ml-auto flex gap-2">
          {isRtsp && <Button onClick={onEdit}>{t("cameras.edit")}</Button>}
          {isRtsp && (
            <Button onClick={camera.enabled ? onSwitchOff : onAskOn}>
              {camera.enabled ? t("cameras.disable") : t("cameras.enable")}
            </Button>
          )}
        </span>
      </div>
      {confirming && <EnableConfirm onConfirm={onConfirmOn} onCancel={onCancelOn} />}
    </li>
  );
}

interface Props {
  status: Status;
  cameras: Camera[];
  /** Camera id to health. A camera missing here shows no dot. */
  health?: Record<string, Health>;
  canEdit: boolean;
  confirmingId: string | null;
  failed: boolean;
  onAdd: () => void;
  onEdit: (camera: Camera) => void;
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
      {p.cameras.length === 0 ? (
        <Card>
          <p className="font-semibold">{t("cameras.emptyTitle")}</p>
          <p className="text-[13px] text-soft">{t("cameras.emptyNext")}</p>
        </Card>
      ) : (
        <ul className="flex flex-col gap-2.5">
          {p.cameras.map((c) => (
            <Row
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
      {p.canEdit && (
        <div>
          <Button variant="primary" onClick={p.onAdd}>
            {t("cameras.add")}
          </Button>
        </div>
      )}
    </div>
  );
}
