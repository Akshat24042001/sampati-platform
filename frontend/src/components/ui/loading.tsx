import { LoaderCircle } from "lucide-react";
import { cn } from "@/lib/utils";

/** A spinning circle in place of "Loading" text. The words stay for screen readers. */
export function Loading({ label, className }: { label: string; className?: string }) {
  return (
    <span role="status" className={cn("flex items-center gap-2 text-soft", className)}>
      <LoaderCircle className="size-5 animate-spin" aria-hidden />
      <span className="sr-only">{label}</span>
    </span>
  );
}
