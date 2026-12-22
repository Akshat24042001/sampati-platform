import type { ReactNode } from "react";
import { Activity, BellRing, Camera, Eye } from "lucide-react";
import { IconBox } from "@/components/ui/section";
import { t, tf } from "@/lib/i18n";
import type { Camera as CameraRow } from "@/features/cameras/types";
import { clockSeconds, trust } from "./format";
import type { Incident, ZoneStates } from "./types";

type Tone = "ok" | "warn" | "bad" | "muted";

function Tile({ icon, tone, label, value, sub }: { icon: ReactNode; tone: Tone; label: string; value: string; sub: string }) {
  return (
    <li className="flex flex-col items-start gap-2 rounded-card border border-line bg-card p-3 shadow-card sm:flex-row sm:items-center sm:gap-3 sm:p-4">
      <IconBox tone={tone}>{icon}</IconBox>
      <div className="min-w-0">
        <div className="truncate text-sm text-soft">{label}</div>
        <div className="font-mono text-xl font-semibold leading-tight">{value}</div>
        <div className="truncate text-xs text-soft">{sub}</div>
      </div>
    </li>
  );
}

interface Props {
  incidents: Incident[] | undefined;
  zones: ZoneStates | undefined;
  cameras: CameraRow[] | undefined;
  updatedAt: number;
}

/** Four numbers at the top. A number that is not known yet shows a dash, never a calm zero. */
export function StatTiles({ incidents, zones, cameras, updatedAt }: Props) {
  const open = incidents?.length;
  const fresh = incidents?.filter((i) => i.status !== "acknowledged").length ?? 0;
  const seen = zones ? trust(zones) : null;
  const on = cameras?.filter((c) => c.enabled).length;
  const dash = "-";
  return (
    <ul className="mb-4 grid grid-cols-2 gap-2.5 sm:gap-3 xl:grid-cols-4">
      <Tile
        icon={<BellRing className="size-5" aria-hidden />}
        tone={open === undefined ? "muted" : open > 0 ? "bad" : "ok"}
        label={t("today.stats.openAlerts")}
        value={open === undefined ? dash : open === 0 ? t("today.stats.none") : String(open)}
        sub={tf("today.stats.openAlertsSub", { count: fresh })}
      />
      <Tile
        icon={<Eye className="size-5" aria-hidden />}
        tone={seen === null || seen.total === 0 ? "muted" : seen.unseen.length > 0 ? "warn" : "ok"}
        label={t("today.stats.zones")}
        value={seen === null ? dash : tf("today.trust.zonesOf", { seen: seen.seen, total: seen.total })}
        sub={t("today.stats.zonesSub")}
      />
      <Tile
        icon={<Camera className="size-5" aria-hidden />}
        tone={on === undefined || on === 0 ? "muted" : "ok"}
        label={t("today.stats.cameras")}
        value={on === undefined || !cameras ? dash : tf("today.trust.zonesOf", { seen: on, total: cameras.length })}
        sub={t("today.stats.camerasSub")}
      />
      <Tile
        icon={<Activity className="size-5" aria-hidden />}
        tone="muted"
        label={t("today.stats.updated")}
        value={updatedAt > 0 ? clockSeconds(updatedAt) : dash}
        sub={t("today.stats.updatedSub")}
      />
    </ul>
  );
}
