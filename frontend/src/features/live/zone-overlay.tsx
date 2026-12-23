import { tf } from "@/lib/i18n";
import { hasLimits, zoneStateLabel } from "@/features/today/format";
import type { StateName, ZoneState } from "@/features/today/types";

const STROKE: Record<StateName, string> = {
  covered: "stroke-ok",
  short: "stroke-short",
  empty: "stroke-bad",
  over_limit: "stroke-bad",
  unknown: "stroke-unknown",
  off: "stroke-unknown",
};
const PERCENT = 100;

/** Zone outlines drawn over the picture. Every outline carries its name and state as words too. */
export function ZoneOverlay({ zones }: { zones: ZoneState[] }) {
  return (
    <svg className="pointer-events-none absolute inset-0 h-full w-full" viewBox="0 0 100 100" preserveAspectRatio="none">
      {zones.map((zone) => {
        const points = zone.polygon.map((p) => `${p.x * PERCENT},${p.y * PERCENT}`).join(" ");
        const label = tf("live.zoneLine", { name: zone.name, state: zoneStateLabel(zone) });
        return (
          <polygon key={zone.zone_key} points={points} fill="none" className={!hasLimits(zone) && zone.state !== "unknown" && zone.state !== "off" ? "stroke-forest" : STROKE[zone.state]} strokeWidth={0.6}>
            <title>{label}</title>
          </polygon>
        );
      })}
    </svg>
  );
}

export function ZoneLabels({ zones }: { zones: ZoneState[] }) {
  return (
    <ul className="absolute bottom-1 left-1 flex flex-col gap-0.5 text-sm">
      {zones.map((zone) => (
        <li key={zone.zone_key} className="rounded-control bg-black/60 px-1.5 py-0.5 text-white">
          {tf("live.zoneLine", { name: zone.name, state: zoneStateLabel(zone) })}
        </li>
      ))}
    </ul>
  );
}
