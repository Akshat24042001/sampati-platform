import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

/** A card with a header row (title, short line, an action on the right) and a body. */
export function Section({
  title,
  sub,
  action,
  children,
  className,
  flush = false,
}: {
  title: ReactNode;
  sub?: ReactNode;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
  /** Body without padding, for lists whose rows have their own. */
  flush?: boolean;
}) {
  return (
    <section className={cn("overflow-hidden rounded-card border border-line bg-card shadow-card", className)}>
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-3 sm:px-5">
        <div className="min-w-0">
          <h2 className="flex items-center gap-2 text-[15px] font-semibold">{title}</h2>
          {sub && <p className="mt-0.5 text-sm text-soft">{sub}</p>}
        </div>
        {action}
      </header>
      <div className={flush ? "" : "p-4 sm:p-5"}>{children}</div>
    </section>
  );
}

/** One row in a Section list: icon, text, and controls on the right. */
export function Row({ icon, title, sub, children, className }: { icon?: ReactNode; title: ReactNode; sub?: ReactNode; children?: ReactNode; className?: string }) {
  return (
    <div className={cn("flex flex-wrap items-center gap-3 border-t border-line px-4 py-3 first:border-t-0 sm:flex-nowrap sm:px-5", className)}>
      {icon}
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2 font-semibold">{title}</div>
        {sub && <div className="mt-0.5 text-sm text-soft">{sub}</div>}
      </div>
      {children && <div className={cn("flex shrink-0 flex-wrap items-center gap-2 max-sm:w-full", icon ? "max-sm:pl-13" : "")}>{children}</div>}
    </div>
  );
}

const TONE = {
  ok: "bg-okbg text-ok-text",
  warn: "bg-shortbg text-short-text",
  bad: "bg-badbg text-bad-text",
  muted: "bg-unknown-bg text-unknown-text",
  dark: "bg-forest text-white",
} as const;

/** A small coloured label. Colour always comes with a word. */
export function Badge({ tone = "muted", dot = false, children }: { tone?: keyof typeof TONE; dot?: boolean; children: ReactNode }) {
  return (
    <span className={cn("inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-xs font-semibold", TONE[tone])}>
      {dot && <span aria-hidden className="size-1.5 rounded-full bg-current" />}
      {children}
    </span>
  );
}

/** A soft square holding an icon, used at the start of rows and cards. */
export function IconBox({ children, tone = "muted", size = "md" }: { children: ReactNode; tone?: keyof typeof TONE; size?: "md" | "lg" }) {
  return (
    <span className={cn("flex shrink-0 items-center justify-center rounded-xl", TONE[tone], size === "lg" ? "size-14" : "size-10")}>
      {children}
    </span>
  );
}

/** What to show when a list is empty: an icon, one line, and the next step. */
export function Empty({ icon, title, sub, action }: { icon?: ReactNode; title: string; sub?: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-2 px-4 py-10 text-center">
      {icon && <span className="text-soft">{icon}</span>}
      <b className="text-[15px]">{title}</b>
      {sub && <p className="max-w-sm text-sm text-soft">{sub}</p>}
      {action}
    </div>
  );
}
