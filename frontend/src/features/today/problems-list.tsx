import { Loading } from "@/components/ui/loading";
import { Check, CircleCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge, Empty, IconBox, Row, Section } from "@/components/ui/section";
import { RuleGlyph } from "@/features/rules/rule-icon";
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

const SEVERITY = {
  low: { text: "today.problems.severity.low", tone: "muted" },
  medium: { text: "today.problems.severity.medium", tone: "warn" },
  high: { text: "today.problems.severity.high", tone: "bad" },
} as const;

function ProblemRow({ incident, zones, pending, onAcknowledge }: {
  incident: Incident;
  zones: ZoneState[];
  pending: boolean;
  onAcknowledge: (id: string) => void;
}) {
  const text = explain(incident, zones);
  const acknowledged = incident.status === "acknowledged";
  const severity = SEVERITY[incident.severity as keyof typeof SEVERITY];
  return (
    <Row
      icon={<IconBox tone={acknowledged ? "ok" : (severity?.tone ?? "muted")}><RuleGlyph measure={incident.measure} compare={incident.compare} value={incident.threshold} /></IconBox>}
      title={
        <>
          <strong>{text.title}</strong>
          {severity ? <Badge tone={severity.tone}>{t(severity.text)}</Badge> : null}
        </>
      }
      sub={
        <>
          {text.detail} {text.since}
          {acknowledged && incident.acknowledged_by ? (
            <span className="block text-ok-text">{tf("today.problems.acknowledgedBy", { name: incident.acknowledged_by })}</span>
          ) : null}
        </>
      }
    >
      {acknowledged ? (
        <Badge tone="ok"><Check className="size-3" aria-hidden />{t("today.problems.acknowledged")}</Badge>
      ) : (
        <Button variant="primary" disabled={pending} onClick={() => onAcknowledge(incident.id)}>
          {pending ? t("today.problems.acknowledging") : t("today.problems.acknowledge")}
        </Button>
      )}
    </Row>
  );
}

export function ProblemsList(props: Props) {
  const title = t("today.problems.heading");
  const sub = t("today.problems.headingSub");
  if (props.status === "loading") {
    return <Section title={title} sub={sub}><Loading label={t("today.problems.loading")} className="justify-center" /></Section>;
  }
  if (props.status === "error") {
    return (
      <Section title={title} sub={sub}>
        <div role="alert" className="flex flex-wrap items-center gap-3">
          <p className="text-bad-text">{t("today.problems.error")}</p>
          <Button onClick={props.onRetry}>{t("today.problems.retry")}</Button>
        </div>
      </Section>
    );
  }
  if (props.incidents.length === 0) {
    return (
      <Section title={title} sub={sub} flush>
        <Empty icon={<CircleCheck className="size-8 text-ok" aria-hidden />} title={t("today.problems.emptyTitle")} sub={t("today.problems.emptyNext")} />
      </Section>
    );
  }
  return (
    <Section title={title} sub={sub} flush>
      {props.failed && <p role="alert" className="px-4 pt-3 text-bad-text sm:px-5">{t("today.problems.acknowledgeFailed")}</p>}
      <ul>
        {props.incidents.map((i) => (
          <li key={i.id}>
            <ProblemRow incident={i} zones={props.zones} pending={props.pendingId === i.id} onAcknowledge={props.onAcknowledge} />
          </li>
        ))}
      </ul>
    </Section>
  );
}
