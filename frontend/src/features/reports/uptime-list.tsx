import { tf } from "@/lib/i18n";
import { percent } from "./chart-math";
import type { CameraUptime } from "./types";

/** Each camera with the share of time it could see, lowest first. */
export function UptimeList({ cameras, unnamed }: { cameras: CameraUptime[]; unnamed: string }) {
  return (
    <ul className="space-y-2.5">
      {cameras.map((c) => {
        const p = percent(c.healthy_share) ?? 0;
        const name = c.name ?? unnamed;
        return (
          <li key={c.camera_id} role="img" aria-label={tf("reports.uptime.row", { camera: name, percent: p })}>
            <div className="flex items-baseline justify-between gap-2 text-sm">
              <span className="truncate">{name}</span>
              <span className="font-mono text-ink">{p}%</span>
            </div>
            <div className="mt-1 h-1.5 rounded-full bg-line">
              <div className="h-full rounded-full bg-ok" style={{ width: `${p}%` }} />
            </div>
          </li>
        );
      })}
    </ul>
  );
}
