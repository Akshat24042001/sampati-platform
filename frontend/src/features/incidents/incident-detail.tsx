"use client";

import { useState, type ReactNode } from "react";
import { Loading } from "@/components/ui/loading";
import { Info } from "@/components/info";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Sheet } from "@/components/ui/sheet";
import { t, tf, type TextKey } from "@/lib/i18n";
import { clockOn, explain } from "@/features/today/format";
import type { Incident, ZoneState } from "@/features/today/types";
import { available } from "./actions";
import type { Action } from "./queries";

interface Props {
  /** Left out while the alert is loading or cannot be found; `placeholder` shows then. */
  incident?: Incident;
  placeholder?: ReactNode;
  zones: ZoneState[];
  canAct: boolean;
  picture: { status: "loading" | "error" | "ready"; url: string | null };
  busy: boolean;
  failed: boolean;
  onAct: (action: Action) => void;
  onClose: () => void;
}

const MARK_TEXT: Record<string, TextKey> = {
  real: "incidents.mark.real",
  false_alert: "incidents.mark.false_alert",
  unsure: "incidents.mark.unsure",
};

/** The alert picture, large, in the middle of the screen. */
export function Lightbox({ url, open, onClose }: { url: string; open: boolean; onClose: () => void }) {
  return (
    <Dialog open={open} title={t("incidents.pictureAlt")} onClose={onClose}>
      {/* eslint-disable-next-line @next/next/no-img-element -- a blob address, nothing to optimise */}
      <img src={url} alt={t("incidents.pictureAlt")} className="mx-auto max-h-[80dvh] w-full object-contain" />
    </Dialog>
  );
}

function Picture({ picture }: { picture: Props["picture"] }) {
  const [large, setLarge] = useState(false);
  if (picture.status === "loading") return <Loading label={t("incidents.loading")} />;
  if (picture.status !== "ready" || !picture.url) return <p role="status" className="text-soft">{t("incidents.noPicture")}</p>;
  return (
    <>
      <button type="button" aria-label={t("incidents.enlarge")} onClick={() => setLarge(true)} className="block w-full shrink-0 cursor-zoom-in overflow-hidden rounded-card bg-black">
        {/* eslint-disable-next-line @next/next/no-img-element -- a blob address, nothing to optimise */}
        <img src={picture.url} alt={t("incidents.pictureAlt")} className="h-auto w-full" />
      </button>
      <Lightbox url={picture.url} open={large} onClose={() => setLarge(false)} />
    </>
  );
}

/** One alert in the side panel: picture in the middle, what to do fixed at the bottom. */
export function IncidentDetail({ incident, placeholder, zones, canAct, picture, busy, failed, onAct, onClose }: Props) {
  const text = incident ? explain(incident, zones) : null;
  const buttons = incident ? available(incident, canAct) : null;
  const mark = incident?.mark ? MARK_TEXT[incident.mark] : undefined;
  const actions = buttons && (buttons.acknowledge || buttons.resolve || buttons.marks.length > 0) ? (
    <div className="flex w-full flex-wrap items-center gap-2">
      {buttons.acknowledge && <Button variant="primary" disabled={busy} onClick={() => onAct("acknowledge")}>{t("incidents.acknowledge")}</Button>}
      {buttons.resolve && <Button variant="primary" disabled={busy} onClick={() => onAct("resolve")}>{t("incidents.resolve")}</Button>}
      {buttons.marks.map((m) => (
        <Button key={m} disabled={busy} onClick={() => onAct(m)}>{t(MARK_TEXT[m])}</Button>
      ))}
      {buttons.marks.length > 0 && <Info text={t("incidents.markInfo")} />}
    </div>
  ) : undefined;
  return (
    <Sheet
      open
      title={text?.title ?? t("incidents.title")}
      description={incident && text ? `${clockOn(incident.opened_at)} \u00b7 ${text.detail}` : undefined}
      onClose={onClose}
      footer={actions}
    >
      {incident ? (
        <div className="flex flex-col gap-4">
          <Picture picture={picture} />
          {incident.found_late && <p className="text-sm">{t("incidents.foundLateHelp")}</p>}
          {mark && <p className="text-sm">{tf("incidents.marked", { mark: t(mark) })}</p>}
          {failed && <p role="alert" className="text-bad-text">{t("incidents.failed")}</p>}
        </div>
      ) : placeholder}
    </Sheet>
  );
}
