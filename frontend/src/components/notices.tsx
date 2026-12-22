"use client";

import { useEffect, useRef } from "react";
import { CircleCheck, CircleX, Info as InfoIcon, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { dismiss, expire, useNotices, useQuestion } from "@/lib/notify";
import { t } from "@/lib/i18n";
import { cn } from "@/lib/utils";

const CHECK_MS = 500;

/** Messages after actions, bottom centre on phones and bottom right on wide screens. */
export function Notices() {
  const list = useNotices();
  useEffect(() => {
    if (list.length === 0) return;
    const timer = window.setInterval(() => expire(), CHECK_MS);
    return () => window.clearInterval(timer);
  }, [list.length]);
  if (list.length === 0) return null;
  return (
    <div aria-live="polite" className="pointer-events-none fixed inset-x-3 bottom-20 z-[70] flex flex-col items-center gap-2 md:inset-x-auto md:bottom-6 md:right-6 md:items-end">
      {list.map((n) => {
        const Icon = n.tone === "ok" ? CircleCheck : n.tone === "error" ? CircleX : InfoIcon;
        return (
          <div key={n.id} role={n.tone === "error" ? "alert" : "status"} className="pointer-events-auto flex w-full max-w-sm items-center gap-3 rounded-card bg-nav px-3.5 py-3 text-sm text-white shadow-lg">
            <Icon aria-hidden className={cn("size-5 shrink-0", n.tone === "ok" ? "text-ok" : n.tone === "error" ? "text-bad" : "text-nav-text")} />
            <span className="min-w-0 flex-1">{n.text}</span>
            {n.action && (
              <button
                type="button"
                className="rounded-control px-2 py-1 font-semibold text-nav-accent hover:bg-nav-active"
                onClick={() => { const run = n.action?.run; dismiss(n.id); void run?.(); }}
              >
                {n.action.label}
              </button>
            )}
            <button type="button" aria-label={t("common.close")} className="text-nav-text hover:text-white" onClick={() => dismiss(n.id)}>
              <X aria-hidden className="size-4" />
            </button>
          </div>
        );
      })}
    </div>
  );
}

/** The one confirm box. Esc or Cancel says no. The safe choice has the focus. */
export function ConfirmBox() {
  const q = useQuestion();
  const cancel = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!q) return;
    cancel.current?.focus();
    const onKey = (e: KeyboardEvent): void => { if (e.key === "Escape") q.answer(false); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [q]);
  if (!q) return null;
  return (
    <div className="fixed inset-0 z-[80] flex items-end justify-center bg-black/45 p-3 sm:items-center" onClick={() => q.answer(false)}>
      <div role="alertdialog" aria-modal="true" aria-label={q.title} className="w-full max-w-sm rounded-card bg-card p-5 shadow-xl" onClick={(e) => e.stopPropagation()}>
        <h2 className="text-[16px] font-semibold">{q.title}</h2>
        {q.body && <p className="mt-1.5 text-sm text-soft">{q.body}</p>}
        <div className="mt-5 flex justify-end gap-2">
          <button ref={cancel} type="button" className="inline-flex min-h-11 items-center rounded-control border border-line bg-card px-3.5 text-sm font-semibold" onClick={() => q.answer(false)}>{t("common.cancel")}</button>
          <Button variant="primary" className={q.danger ? "border-bad bg-bad hover:border-bad-text hover:bg-bad-text" : ""} onClick={() => q.answer(true)}>{q.confirm}</Button>
        </div>
      </div>
    </div>
  );
}
