"use client";

import { ChevronLeft, ChevronRight } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { t, tf } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import type { Camera } from "@/features/cameras/types";
import { hasLimits } from "@/features/today/format";
import type { ZoneState } from "@/features/today/types";

export type Tone = "bad" | "short" | "ok" | "unknown" | "none";

const DOT: Record<Tone, string> = {
  bad: "bg-bad",
  short: "bg-short",
  ok: "bg-ok",
  unknown: "bg-unknown",
  none: "bg-line",
};

const PHONE_QUERY = "(max-width: 767px)";

/** True on phone-width screens. Starts false so the first paint matches the static page. */
export function useIsPhone(): boolean {
  const [phone, setPhone] = useState(false);
  useEffect(() => {
    const media = window.matchMedia(PHONE_QUERY);
    const update = (): void => setPhone(media.matches);
    update();
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);
  return phone;
}

function zoneTone(z: ZoneState): Tone {
  if (z.state === "unknown" || z.state === "off") return "unknown";
  // A zone with no rule limits (D51) is never a problem by its count.
  if (!hasLimits(z)) return "ok";
  if (z.max_people === 0) return z.state === "covered" ? "ok" : "bad";
  if (z.state === "empty" || z.state === "over_limit") return "bad";
  return z.state === "short" ? "short" : "ok";
}

const ORDER: Tone[] = ["bad", "short", "unknown", "ok"];

/** The worst state among a camera's zones; "none" when it has no zone. */
export function cameraTone(cameraId: string, zones: ZoneState[]): Tone {
  const tones = zones.filter((z) => z.camera_id === cameraId).map(zoneTone);
  return ORDER.find((tone) => tones.includes(tone)) ?? "none";
}

/** Camera names as chips that scroll sideways. The dot shows the worst zone on that camera. */
export function CameraStrip({
  cameras,
  zones,
  selected,
  onSelect,
}: {
  cameras: Camera[];
  zones: ZoneState[];
  selected: string | null;
  onSelect: (id: string) => void;
}) {
  const strip = useRef<HTMLDivElement>(null);
  useEffect(() => {
    strip.current?.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: "nearest", inline: "center", behavior: "smooth" });
  }, [selected]);
  return (
    <div ref={strip} role="tablist" aria-label={t("live.pickCamera")} className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1 [scrollbar-width:none]">
      {cameras.map((c) => {
        const on = c.id === selected;
        return (
          <button
            key={c.id}
            type="button"
            role="tab"
            aria-selected={on}
            onClick={() => onSelect(c.id)}
            className={cn(
              "flex min-h-11 shrink-0 items-center gap-2 rounded-full border px-3.5 text-sm font-semibold",
              on ? "border-forest bg-forest text-white" : "border-line bg-card text-ink",
            )}
          >
            <span aria-hidden className={cn("size-2 rounded-full", DOT[cameraTone(c.id, zones)])} />
            {c.name}
          </button>
        );
      })}
    </div>
  );
}

/** Previous and next arrows over the big phone tile. */
export function StepButtons({ index, total, onStep }: { index: number; total: number; onStep: (next: number) => void }) {
  if (total < 2) return null;
  const btn = "absolute top-1/2 z-10 flex size-11 -translate-y-1/2 items-center justify-center rounded-full bg-black/55 text-white backdrop-blur-sm";
  return (
    <>
      <button type="button" aria-label={t("live.prevCamera")} className={cn(btn, "left-2")} onClick={() => onStep((index - 1 + total) % total)}>
        <ChevronLeft aria-hidden className="size-5" />
      </button>
      <button type="button" aria-label={t("live.nextCamera")} className={cn(btn, "right-2")} onClick={() => onStep((index + 1) % total)}>
        <ChevronRight aria-hidden className="size-5" />
      </button>
      <span className="sr-only">{tf("live.cameraOf", { n: index + 1, total })}</span>
    </>
  );
}
