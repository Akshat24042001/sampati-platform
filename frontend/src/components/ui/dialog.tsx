"use client";

import { useRef, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { X } from "lucide-react";
import { t } from "@/lib/i18n";
import { useModal } from "./use-modal";

/** A large box in the middle of the screen, above any side panel. Esc, Close or a click outside shut it. */
export function Dialog({ open, title, onClose, children }: { open: boolean; title: string; onClose: () => void; children: ReactNode }) {
  const box = useRef<HTMLDivElement>(null);
  useModal(open, box, onClose);
  if (!open || typeof document === "undefined") return null;
  return createPortal(
    <div className="fixed inset-0 z-[70] flex items-center justify-center bg-black/70 p-2 sm:p-6" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div ref={box} role="dialog" aria-modal="true" aria-label={title} className="flex max-h-full w-full max-w-5xl flex-col rounded-card bg-card shadow-xl">
        <header className="flex items-center gap-3 border-b border-line px-4 py-2">
          <h2 className="min-w-0 flex-1 text-[16px] font-semibold">{title}</h2>
          <button type="button" onClick={onClose} className="inline-flex min-h-11 cursor-pointer items-center gap-1.5 rounded-control px-3 text-sm font-semibold hover:bg-paper">
            <X aria-hidden className="size-5" />
            {t("common.close")}
          </button>
        </header>
        <div className="min-h-0 flex-1 overflow-auto p-2 sm:p-4">{children}</div>
      </div>
    </div>,
    document.body,
  );
}
