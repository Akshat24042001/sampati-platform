import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import { t, tf } from "@/lib/i18n";
import { clock, clockOn, segments, zoneStateLabel } from "./format";
import { StateTag } from "./state-tag";
import type { StateName, ZoneState, ZoneStates } from "./types";

interface Props {
  status: "loading" | "error" | "ready";
  data: ZoneStates | undefined;
  onRetry: () => void;
}

const FILL: Record<StateName, string> = {
  covered: "bg-ok",
  short: "bg-short",
  empty: "bg-bad",
  over_limit: "bg-bad",
  unknown: "",
  off: "",
};

/** Grey stripes for Can't see, so it never looks like a calm green or an empty red. */
const STRIPES = "repeating-linear-gradient(45deg, var(--color-unknown) 0 4px, var(--color-card) 4px 8px)";

function Bar({ zone, data }: { zone: ZoneState; data: ZoneStates }) {
  const parts = segments(zone.periods, data.day_start, data.now);
  const since = zone.since ? clockOn(zone.since) : t("today.strip.noData");
  return (
    <div
      role="img"
      aria-label={tf("today.strip.label", { zone: zone.name, state: zoneStateLabel(zone), time: since })}
      className="flex h-[22px] overflow-hidden rounded-control border border-line bg-card"
    >
      {parts.map((p) => (
        <i
          key={p.from + p.state}
          className={cn("block h-full", FILL[p.state])}
          style={{ width: `${p.widthPercent}%`, ...(p.state === "unknown" ? { backgroundImage: STRIPES } : {}) }}
        />
      ))}
    </div>
  );
}

export function ShiftStrip({ status, data, onRetry }: Props) {
  let body;
  if (status === "loading") {
    body = <p role="status" className="text-soft">{t("today.strip.loading")}</p>;
  } else if (status === "error" || !data) {
    body = (
      <div role="alert">
        <p className="mb-2 text-bad-text">{t("today.strip.error")}</p>
        <Button onClick={onRetry}>{t("today.problems.retry")}</Button>
      </div>
    );
  } else if (data.zones.length === 0) {
    body = (
      <div>
        <strong>{t("today.strip.emptyTitle")}</strong>
        <p className="text-soft">{t("today.strip.emptyNext")}</p>
      </div>
    );
  } else {
    body = (
      <div>
        <div className="hidden grid-cols-[150px_1fr_92px] gap-3 pb-1 font-mono sm:grid text-sm text-soft">
          <span />
          <span className="flex justify-between"><span>{clock(data.day_start)}</span><span>{t("today.strip.now")}</span></span>
          <span />
        </div>
        {data.zones.map((zone) => (
          <div key={zone.zone_key} className="grid grid-cols-[1fr_auto] items-center gap-x-3 gap-y-1 py-1.5 sm:grid-cols-[150px_1fr_92px]">
            <strong>{zone.name}</strong>
            <div className="order-last col-span-2 sm:order-none sm:col-span-1"><Bar zone={zone} data={data} /></div>
            <StateTag state={zone.state} restricted={zone.max_people === 0} />
          </div>
        ))}
      </div>
    );
  }
  return (
    <Card role="region" aria-label={t("today.strip.title")}>
      <CardTitle>{t("today.strip.title")}</CardTitle>
      {body}
    </Card>
  );
}
