import * as React from "react";
import { ChevronDown } from "lucide-react";
import { cn } from "@/lib/utils";

/**
 * The one dropdown style for the whole app: the phone's own picker (best on touch),
 * drawn to match inputs and buttons, with a clear arrow.
 */
export function Select({ className, children, compact = false, ...props }: React.ComponentProps<"select"> & { compact?: boolean }) {
  return (
    <span className={cn("relative inline-flex", className)}>
      <select
        {...props}
        className={cn(
          "w-full cursor-pointer appearance-none truncate rounded-control border border-line bg-card pl-3 pr-9 text-sm font-medium text-ink transition-colors hover:border-line-strong focus:border-forest focus:outline-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-short/60 disabled:cursor-not-allowed disabled:opacity-60",
          compact ? "h-9" : "h-11",
        )}
      >
        {children}
      </select>
      <ChevronDown aria-hidden className="pointer-events-none absolute right-2.5 top-1/2 size-4 -translate-y-1/2 text-soft" />
    </span>
  );
}
