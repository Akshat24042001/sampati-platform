import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

/** A small row of joined choices where one is selected. */
export function Segmented<T extends string | number>({
  label,
  options,
  value,
  onChange,
  className,
}: {
  label: string;
  options: { value: T; label: string; icon?: ReactNode }[];
  value: T;
  onChange: (value: T) => void;
  className?: string;
}) {
  return (
    <div role="group" aria-label={label} className={cn("inline-flex rounded-control border border-line bg-card p-0.5", className)}>
      {options.map((o) => (
        <button
          key={String(o.value)}
          type="button"
          aria-pressed={o.value === value}
          onClick={() => onChange(o.value)}
          className={cn(
            "inline-flex min-h-9 items-center justify-center gap-1.5 rounded-[5px] px-3 text-sm font-semibold",
            o.value === value ? "bg-forest text-white" : "text-soft hover:text-ink",
          )}
        >
          {o.icon}
          {o.label}
        </button>
      ))}
    </div>
  );
}
