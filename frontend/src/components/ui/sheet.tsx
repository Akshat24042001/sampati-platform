"use client";

import { useRef, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { X } from "lucide-react";
import { confirmAction } from "@/lib/notify";
import { t } from "@/lib/i18n";
import { useModal } from "./use-modal";

/**
 * The one place where things are added or changed: a panel from the right on wide screens and the
 * whole screen on phones, so the list behind it never moves. Esc, the X and a click outside close it;
 * when `dirty` is true it first asks whether to throw the changes away.
 */
export function Sheet({ open, title, description, dirty = false, onClose, footer, children, wide = false, xl = false }: {
  open: boolean;
  title: string;
  description?: string;
  dirty?: boolean;
  onClose: () => void;
  footer?: ReactNode;
  children: ReactNode;
  wide?: boolean;
  /** For work that needs room, like marking pictures. */
  xl?: boolean;
}) {
  const panel = useRef<HTMLDivElement>(null);
  const latest = useRef({ dirty, onClose });
  latest.current = { dirty, onClose };
  useModal(open, panel, () => void requestClose());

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
    <div className="fixed inset-0 z-[60] flex items-stretch justify-end bg-black/35" onMouseDown={(e) => { if (e.target === e.currentTarget) void requestClose(); }}>
      <div
        ref={panel}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className={`flex h-dvh w-full flex-col bg-card shadow-xl sm:w-[80vw] ${xl ? "lg:w-[900px]" : wide ? "lg:w-[600px]" : "lg:w-[520px]"}`}
      >
        <header className="flex items-start gap-3 border-b border-line px-5 py-4">
          <div className="min-w-0 flex-1">
            <h2 className="text-[16px] font-semibold">{title}</h2>
            {description && <p className="mt-0.5 text-sm text-soft">{description}</p>}
          </div>
          <button type="button" aria-label={t("common.close")} onClick={() => void requestClose()} className="-m-2 flex h-11 min-w-11 cursor-pointer items-center justify-center gap-1.5 rounded-control px-2 text-sm font-semibold text-soft hover:bg-paper hover:text-ink">
            <X aria-hidden className="size-5" />
            <span className="sm:hidden">{t("common.close")}</span>
          </button>
        </header>
        <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">{children}</div>
        {footer && <footer className="flex flex-wrap justify-end gap-2 border-t border-line bg-paper px-5 py-3">{footer}</footer>}
      </div>
    </div>,
    document.body,
  );
}
