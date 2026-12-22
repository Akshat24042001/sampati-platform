import Link from "next/link";
import { Check, ChevronRight } from "lucide-react";
import { Badge, IconBox, Row, Section } from "@/components/ui/section";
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
    { label: "today.setup.rule", href: "/rules/", done: ruleCount > 0 },
  ];
}

/** A short checklist. Hidden when every step is done. */
export function SetupCard({ steps }: { steps: SetupStep[] }) {
  if (steps.every((s) => s.done)) return null;
  return (
    <Section
      className="mb-4"
      flush
      title={<>{t("today.setup.title")} <Info text={t("today.setup.info")} /></>}
    >
      {steps.map((s) => (
        <Row
          key={s.label}
          icon={<IconBox tone={s.done ? "ok" : "warn"}>{s.done ? <Check className="size-5" aria-hidden /> : <ChevronRight className="size-5" aria-hidden />}</IconBox>}
          title={<span className={s.done ? "text-soft" : ""}>{t(s.label)}</span>}
        >
          {s.done ? (
            <Badge tone="ok">{t("today.setup.done")}</Badge>
          ) : (
            <Link href={s.href} className="inline-flex min-h-11 items-center rounded-control border border-line px-3.5 text-sm font-semibold">
              {t("today.setup.open")}
            </Link>
          )}
        </Row>
      ))}
    </Section>
  );
}
