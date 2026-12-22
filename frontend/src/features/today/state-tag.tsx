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

/** Colour always comes with a word. */
export function StateTag({ state, restricted = false }: { state: StateName; restricted?: boolean }) {
  return (
    <span className={cn("inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-sm font-semibold", TAG[state])}>
      <span aria-hidden className="size-2 rounded-full bg-current" />
      {stateLabel(state, restricted)}
    </span>
  );
}
