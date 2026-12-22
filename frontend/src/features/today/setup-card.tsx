import Link from "next/link";
import { Card } from "@/components/ui/card";
import { Info } from "@/components/info";
import { t, type TextKey } from "@/lib/i18n";
import { zonesOf } from "@/features/cameras/health";
import type { Camera } from "@/features/cameras/types";
import type { ZoneState } from "./types";

const RTSP_KIND = "rtsp";

export interface SetupStep {
  label: TextKey;
  href: string;
  done: boolean;
}

/** The three things that must be true before zones are watched. */
export function setupSteps(cameras: Camera[], zones: ZoneState[], ruleCount: number): SetupStep[] {
  const real = cameras.filter((c) => c.source_kind === RTSP_KIND);
  const on = real.filter((c) => c.enabled);
  return [
    { label: "today.setup.cameras", href: "/cameras/", done: on.length > 0 },
    { label: "today.setup.zones", href: "/zones/", done: on.length > 0 && on.every((c) => zonesOf(c.id, zones).length > 0) },
    { label: "today.setup.rule", href: "/zones/", done: ruleCount > 0 },
  ];
}

/** A short checklist. Hidden when every step is done. */
export function SetupCard({ steps }: { steps: SetupStep[] }) {
  if (steps.every((s) => s.done)) return null;
  return (
    <Card className="mb-[18px]">
      <h2 className="mb-2 flex items-center gap-1.5 text-[15px] font-semibold">
        {t("today.setup.title")} <Info text={t("today.setup.info")} />
      </h2>
      <ul className="flex flex-col gap-1.5">
        {steps.map((s) => (
          <li key={s.label} className="flex items-center gap-2">
            <span aria-hidden>{s.done ? "\u2713" : "\u25CB"}</span>
            <span className={s.done ? "text-soft" : "font-semibold"}>{t(s.label)}</span>
            {!s.done && <Link href={s.href} className="ml-auto text-[13px] font-semibold underline">{t("today.setup.open")}</Link>}
          </li>
        ))}
      </ul>
    </Card>
  );
}
