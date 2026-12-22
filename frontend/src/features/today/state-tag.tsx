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
export function StateTag({ state }: { state: StateName }) {
  return <span className={cn("rounded-control px-2 py-0.5 text-sm font-semibold", TAG[state])}>{stateLabel(state)}</span>;
}
