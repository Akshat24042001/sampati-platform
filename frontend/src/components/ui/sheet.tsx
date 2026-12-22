"use client";

import { useEffect, useRef, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { X } from "lucide-react";
import { confirmAction } from "@/lib/notify";
import { t } from "@/lib/i18n";

const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

/**
 * The one place where things are added or changed: a panel from the right on wide screens and from
 * the bottom on phones, so the list behind it never moves. Esc, the X and a click outside close it;
 * when `dirty` is true it first asks whether to throw the changes away.
 */
export function Sheet({ open, title, description, dirty = false, onClose, footer, children, wide = false }: {
  open: boolean;
  title: string;
  description?: string;
  dirty?: boolean;
  onClose: () => void;
  footer?: ReactNode;
  children: ReactNode;
  wide?: boolean;
}) {
  const panel = useRef<HTMLDivElement>(null);
  const latest = useRef({ dirty, onClose });
  latest.current = { dirty, onClose };

  useEffect(() => {
    if (!open) return;
    const before = document.activeElement as HTMLElement | null;
    panel.current?.querySelector<HTMLElement>(FOCUSABLE)?.focus();
    const onKey = (e: KeyboardEvent): void => {
      if (e.key === "Escape") { e.preventDefault(); void requestClose(); }
      if (e.key !== "Tab" || !panel.current) return;
      const items = Array.from(panel.current.querySelectorAll<HTMLElement>(FOCUSABLE));
      if (items.length === 0) return;
      const first = items[0];
      const last = items[items.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    };
    document.addEventListener("keydown", onKey);
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = overflow;
      before?.focus();
    };
  }, [open]);

  async function requestClose(): Promise<void> {
    const { dirty: changed, onClose: close } = latest.current;
    if (changed) {
      const yes = await confirmAction({ title: t("sheet.discardTitle"), body: t("sheet.discardBody"), confirm: t("sheet.discard") });
      if (!yes) return;
    }
    close();
  }

  if (!open || typeof document === "undefined") return null;
  return createPortal(
    <div className="fixed inset-0 z-[60] flex items-end justify-end bg-black/35 sm:items-stretch" onMouseDown={(e) => { if (e.target === e.currentTarget) void requestClose(); }}>
      <div
        ref={panel}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className={`flex max-h-[92dvh] w-full flex-col rounded-t-card bg-card shadow-xl sm:max-h-none sm:rounded-none ${wide ? "sm:w-[640px]" : "sm:w-[460px]"}`}
      >
        <header className="flex items-start gap-3 border-b border-line px-5 py-4">
          <div className="min-w-0 flex-1">
            <h2 className="text-[16px] font-semibold">{title}</h2>
            {description && <p className="mt-0.5 text-sm text-soft">{description}</p>}
          </div>
          <button type="button" aria-label={t("common.close")} onClick={() => void requestClose()} className="-m-2 flex size-11 items-center justify-center rounded-control text-soft hover:bg-paper hover:text-ink">
            <X aria-hidden className="size-5" />
          </button>
        </header>
        <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">{children}</div>
        {footer && <footer className="flex flex-wrap justify-end gap-2 border-t border-line bg-paper px-5 py-3">{footer}</footer>}
      </div>
    </div>,
    document.body,
  );
}
