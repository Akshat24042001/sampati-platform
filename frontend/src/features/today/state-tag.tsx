import { cn } from "@/lib/utils";
import { stateLabel } from "./format";
import type { StateName } from "./types";

const TAG: Record<StateName, string> = {
  covered: "bg-okbg text-ok-text",
  short: "bg-shortbg text-short-text",
  empty: "bg-badbg text-bad-text",
  over_limit: "bg-badbg text-bad-text",
  unknown: "bg-line text-soft",
  off: "bg-card text-soft border border-line",
};

/** Neutral look for a zone with no limits (D51): there is nothing good or bad about its count. */
const PLAIN = "bg-tile text-ink";

/** Colour always comes with a word. `label` replaces the state word for a zone with no limits. */
export function StateTag({ state, restricted = false, label }: { state: StateName; restricted?: boolean; label?: string }) {
  const plain = label !== undefined && state !== "unknown" && state !== "off";
  return (
    <span className={cn("inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-sm font-semibold", plain ? PLAIN : TAG[state])}>
      <span aria-hidden className="size-2 rounded-full bg-current" />
      {plain ? label : stateLabel(state, restricted)}
    </span>
  );
}
