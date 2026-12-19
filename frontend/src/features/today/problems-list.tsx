import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { t, tf } from "@/lib/i18n";
import { explain } from "./format";
import type { Incident, ZoneState } from "./types";

interface Props {
  status: "loading" | "error" | "ready";
  incidents: Incident[];
  zones: ZoneState[];
  pendingId: string | null;
  failed: boolean;
  onAcknowledge: (id: string) => void;
  onRetry: () => void;
}

const SEVERITY_TEXT = {
  low: "today.problems.severity.low",
  medium: "today.problems.severity.medium",
  high: "today.problems.severity.high",
} as const;

function Row({ incident, zones, pending, onAcknowledge }: {
  incident: Incident;
  zones: ZoneState[];
  pending: boolean;
  onAcknowledge: (id: string) => void;
}) {
  const text = explain(incident, zones);
  const acknowledged = incident.status === "acknowledged";
  const severity = SEVERITY_TEXT[incident.severity as keyof typeof SEVERITY_TEXT];
  return (
    <li className="grid grid-cols-[1fr_auto] items-center gap-3 border-b border-line px-4 py-3 last:border-b-0">
      <div>
        <strong>{text.title}</strong>
        <div className="text-[13px] text-soft">
          {text.detail} {text.since}
          {severity ? ` · ${t(severity)}` : ""}
        </div>
        {acknowledged && incident.acknowledged_by && (
          <div className="text-[13px] text-ok-text">
            {tf("today.problems.acknowledgedBy", { name: incident.acknowledged_by })}
          </div>
        )}
      </div>
      {acknowledged ? (
        <span className="text-[13px] font-semibold text-ok-text">{t("today.problems.acknowledged")}</span>
      ) : (
        <Button variant="primary" disabled={pending} onClick={() => onAcknowledge(incident.id)}>
          {pending ? t("today.problems.acknowledging") : t("today.problems.acknowledge")}
        </Button>
      )}
    </li>
  );
}

export function ProblemsList(props: Props) {
  if (props.status === "loading") {
    return <Card role="status"><p className="text-soft">{t("today.problems.loading")}</p></Card>;
  }
  if (props.status === "error") {
    return (
      <Card role="alert">
        <p className="mb-2 text-bad-text">{t("today.problems.error")}</p>
        <Button onClick={props.onRetry}>{t("today.problems.retry")}</Button>
      </Card>
    );
  }
  if (props.incidents.length === 0) {
    return (
      <Card>
        <strong>{t("today.problems.emptyTitle")}</strong>
        <p className="text-soft">{t("today.problems.emptyNext")}</p>
      </Card>
    );
  }
  return (
    <Card className="p-0">
      {props.failed && (
        <p role="alert" className="px-4 pt-3 text-bad-text">{t("today.problems.acknowledgeFailed")}</p>
      )}
      <ul>
        {props.incidents.map((i) => (
          <Row
            key={i.id}
            incident={i}
            zones={props.zones}
            pending={props.pendingId === i.id}
            onAcknowledge={props.onAcknowledge}
          />
        ))}
      </ul>
    </Card>
  );
}
