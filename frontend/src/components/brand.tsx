import { t } from "@/lib/i18n";
import { cn } from "@/lib/utils";

/** The Sampati mark (Shield Wing). The wing takes the text colour. The dot is sky blue on dark and cobalt on light. */
function LogoMark({ className, onLight }: { className?: string; onLight?: boolean }) {
  return (
    <svg aria-hidden viewBox="4 20 56 32" className={className}>
      <path d="M6 48A26 26 0 0 1 58 48H48A16 16 0 0 0 16 48Z" className="fill-current" />
      <circle cx="32" cy="44" r="6" className={onLight ? "fill-cobalt" : "fill-nav-accent"} />
    </svg>
  );
}

/** Mark and name. Set the text colour on the parent or with `className`. */
export function Brand({ className, onLight }: { className?: string; onLight?: boolean }) {
  return (
    <span className={cn("flex items-center gap-2.5", className)}>
      <LogoMark className="h-[18px] w-auto" onLight={onLight} />
      <b className="text-[18px] font-semibold tracking-tight">{t("app.name")}</b>
    </span>
  );
}
