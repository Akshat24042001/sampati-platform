import { Card, CardTitle } from "@/components/ui/card";
import { t, tf } from "@/lib/i18n";
import { clockSeconds, trust } from "./format";
import type { ZoneStates } from "./types";

interface Props {
  data: ZoneStates | undefined;
  /** When the numbers were last fetched, in milliseconds. */
  updatedAt: number;
}

export function TrustCard({ data, updatedAt }: Props) {
  const found = data ? trust(data) : null;
  return (
    <Card>
      <CardTitle>{t("today.trust.title")}</CardTitle>
      {found && found.total > 0 ? (
        <>
          <div className="flex justify-between py-1.5">
            <span>{t("today.trust.zonesSeen")}</span>
            <strong className="font-mono">{tf("today.trust.zonesOf", { seen: found.seen, total: found.total })}</strong>
          </div>
          {updatedAt > 0 && (
            <div className="flex justify-between py-1.5">
              <span>{t("today.trust.lastUpdate")}</span>
              <strong className="font-mono">{clockSeconds(updatedAt)}</strong>
            </div>
          )}
          {found.unseen.map((zone) => (
            <p key={zone} className="mt-2.5 text-[13px] text-soft">{tf("today.trust.cantSee", { zone })}</p>
          ))}
          {found.unseen.length === 0 && <p className="mt-2.5 text-[13px] text-soft">{t("today.trust.allSeen")}</p>}
        </>
      ) : (
        <p className="text-soft">{t("today.trust.noZones")}</p>
      )}
    </Card>
  );
}
