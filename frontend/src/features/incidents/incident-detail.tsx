import { Loading } from "@/components/ui/loading";
import { Info } from "@/components/info";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { t, tf, type TextKey } from "@/lib/i18n";
import { explain } from "@/features/today/format";
import type { Incident, ZoneState } from "@/features/today/types";
import { available } from "./actions";
import type { Action } from "./queries";

interface Props {
  incident: Incident;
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

export function IncidentDetail({ incident, zones, canAct, picture, busy, failed, onAct, onClose }: Props) {
  const text = explain(incident, zones);
  const buttons = available(incident, canAct);
  const mark = incident.mark ? MARK_TEXT[incident.mark] : undefined;
  return (
    <Card className="mt-4 flex flex-col gap-4">
      <div className="flex items-center gap-3">
        <strong className="text-[17px]">{text.title}</strong>
        <Button className="ml-auto" onClick={onClose}>{t("incidents.close")}</Button>
      </div>
      {picture.status === "ready" && picture.url ? (
        // A blob address of a saved picture; nothing to optimise.
        // eslint-disable-next-line @next/next/no-img-element
        <img src={picture.url} alt={t("incidents.pictureAlt")} className="max-h-[70vh] w-full rounded-card bg-black object-contain" />
      ) : (
        picture.status === "loading" ? <Loading label={t("incidents.loading")} /> : <p role="status" className="text-soft">{t("incidents.noPicture")}</p>
      )}
      {mark && <p className="text-sm">{tf("incidents.marked", { mark: t(mark) })}</p>}
      {failed && <p role="alert" className="text-bad-text">{t("incidents.failed")}</p>}
      <div className="flex flex-wrap items-center gap-2">
        {buttons.acknowledge && <Button variant="primary" disabled={busy} onClick={() => onAct("acknowledge")}>{t("incidents.acknowledge")}</Button>}
        {buttons.resolve && <Button variant="primary" disabled={busy} onClick={() => onAct("resolve")}>{t("incidents.resolve")}</Button>}
        {buttons.marks.map((m) => (
          <Button key={m} disabled={busy} onClick={() => onAct(m)}>{t(MARK_TEXT[m])}</Button>
        ))}
        {buttons.marks.length > 0 && <Info text={t("incidents.markInfo")} />}
      </div>
    </Card>
  );
}
