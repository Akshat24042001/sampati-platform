"use client";

import type { ReactNode } from "react";
import { Check } from "lucide-react";
import { cn } from "@/lib/utils";

interface CheckboxProps {
  checked: boolean;
  onChange: (checked: boolean) => void;
  /** What ticking it means, shown next to the box. */
  children: ReactNode;
  id?: string;
  className?: string;
  /** Why it cannot be ticked now. Shown under the label and as the title, so a disabled box is never a mystery. */
  disabledReason?: string;
}

const FOCUS = "peer-focus-visible:ring-2 peer-focus-visible:ring-short/60";

/**
 * A themed checkbox. The real input stays (screen readers, Space to tick, forms); it is hidden
 * visually and the drawn box follows it.
 */
export function Checkbox({ checked, onChange, children, id, className, disabledReason }: CheckboxProps) {
  const disabled = disabledReason !== undefined;
  return (
    <label className={cn("flex items-start gap-3", disabled ? "cursor-not-allowed" : "cursor-pointer", className)} title={disabledReason}>
      <input id={id} type="checkbox" className="peer sr-only" checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} />
      <span
        aria-hidden
        className={cn(
          "mt-0.5 inline-flex size-5 shrink-0 items-center justify-center rounded-control border transition-colors",
          checked ? "border-ink bg-ink text-white" : "border-line bg-card",
          !disabled && !checked && "hover:border-line-strong",
          disabled && "opacity-60",
          FOCUS,
        )}
      >
        {checked ? <Check className="size-3.5" strokeWidth={3} /> : null}
      </span>
      <span className="min-w-0">
        {children}
        {disabled ? <span className="block text-sm text-soft">{disabledReason}</span> : null}
      </span>
    </label>
  );
}

interface ChipProps {
  checked: boolean;
  onChange: (checked: boolean) => void;
  children: ReactNode;
}

/** A pill to pick one of several items, with a check mark when picked. Same real checkbox inside. */
export function CheckChip({ checked, onChange, children }: ChipProps) {
  return (
    <label className="inline-flex cursor-pointer">
      <input type="checkbox" className="peer sr-only" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      <span
        className={cn(
          "inline-flex min-h-11 items-center gap-1.5 rounded-full border px-3.5 text-sm font-semibold transition-colors",
          checked ? "border-ink bg-ink text-white" : "border-line bg-card text-ink hover:border-line-strong",
          FOCUS,
        )}
      >
        {checked ? <Check className="size-4" aria-hidden strokeWidth={3} /> : null}
        {children}
      </span>
    </label>
  );
}
