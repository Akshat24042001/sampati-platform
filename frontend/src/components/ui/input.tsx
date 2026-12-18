import * as React from "react";
import { cn } from "@/lib/utils";

export function Input({ className, type = "text", ...props }: React.ComponentProps<"input">) {
  return (
    <input
      type={type}
      className={cn(
        "w-full rounded-control border border-line bg-card px-3 py-2 text-ink placeholder:text-soft",
        className,
      )}
      {...props}
    />
  );
}
