"use client";

import * as React from "react";
import { createPortal } from "react-dom";
import { Check, ChevronDown, Search } from "lucide-react";
import { t } from "@/lib/i18n";
import { cn } from "@/lib/utils";

/** Lists longer than this get a search box. */
const SEARCH_FROM = 8;
/** Room kept between the list and the screen edge, and the list's tallest size. */
const EDGE = 8;
const MAX_LIST = 320;

interface Choice {
  value: string;
  label: string;
  disabled: boolean;
}

function choicesOf(select: HTMLSelectElement): Choice[] {
  return Array.from(select.options).map((o) => ({ value: o.value, label: o.text, disabled: o.disabled }));
}

/** Set the real select's value and fire its change event, so callers' onChange works unchanged. */
function pick(select: HTMLSelectElement, value: string): void {
  const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value")?.set;
  setter?.call(select, value);
  select.dispatchEvent(new Event("change", { bubbles: true }));
}

function finePointer(): boolean {
  return typeof window !== "undefined" && window.matchMedia("(pointer: fine)").matches;
}

/**
 * The one dropdown for the whole app. On phones and tablets the phone's own picker opens (best on
 * touch). With a mouse, a list in the app's own style opens instead, with search for long lists.
 * Underneath it is always a real select, so forms, keyboard use and tests keep working.
 */
export function Select({ className, children, compact = false, ...props }: React.ComponentProps<"select"> & { compact?: boolean }) {
  const ref = React.useRef<HTMLSelectElement>(null);
  const [open, setOpen] = React.useState<{ anchor: HTMLSelectElement; rect: DOMRect; choices: Choice[]; current: string } | null>(null);

  function onMouseDown(e: React.MouseEvent<HTMLSelectElement>): void {
    props.onMouseDown?.(e);
    const select = ref.current;
    if (!select || props.disabled || !finePointer()) return;
    e.preventDefault();
    select.focus();
    setOpen(open ? null : { anchor: select, rect: select.getBoundingClientRect(), choices: choicesOf(select), current: select.value });
  }

  return (
    <span className={cn("relative inline-flex", className)}>
      <select
        {...props}
        ref={ref}
        onMouseDown={onMouseDown}
        className={cn(
          "w-full cursor-pointer appearance-none truncate rounded-control border border-line bg-card pl-3 pr-9 text-sm font-medium text-ink transition-colors hover:border-line-strong focus:border-forest focus:outline-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-short/60 disabled:cursor-not-allowed disabled:opacity-60",
          compact ? "h-9" : "h-11",
        )}
      >
        {children}
      </select>
      <ChevronDown aria-hidden className={cn("pointer-events-none absolute right-2.5 top-1/2 size-4 -translate-y-1/2 text-soft transition-transform", open && "rotate-180")} />
      {open && (
        <ChoiceList
          anchor={open.anchor}
          rect={open.rect}
          choices={open.choices}
          current={open.current}
          label={props["aria-label"] ?? ""}
          onClose={() => { setOpen(null); ref.current?.focus(); }}
          onPick={(v) => { if (ref.current) pick(ref.current, v); setOpen(null); ref.current?.focus(); }}
        />
      )}
    </span>
  );
}

function ChoiceList({ anchor, rect, choices, current, label, onClose, onPick }: {
  anchor: HTMLSelectElement;
  rect: DOMRect;
  choices: Choice[];
  current: string;
  label: string;
  onClose: () => void;
  onPick: (value: string) => void;
}) {
  const [query, setQuery] = React.useState("");
  const shown = choices.filter((c) => c.label.toLowerCase().includes(query.trim().toLowerCase()));
  const [active, setActive] = React.useState(() => Math.max(0, shown.findIndex((c) => c.value === current)));
  const list = React.useRef<HTMLUListElement>(null);
  const box = React.useRef<HTMLDivElement>(null);

  React.useEffect(() => {
    // The click that opened the list reaches the window too: ignore clicks on the dropdown itself.
    const away = (e: MouseEvent): void => {
      const target = e.target as Node;
      if (box.current?.contains(target) || anchor.contains(target)) return;
      onClose();
    };
    const moved = (): void => onClose();
    window.addEventListener("mousedown", away);
    window.addEventListener("resize", moved);
    window.addEventListener("scroll", moved, true);
    return () => {
      window.removeEventListener("mousedown", away);
      window.removeEventListener("resize", moved);
      window.removeEventListener("scroll", moved, true);
    };
  }, [onClose, anchor]);

  React.useEffect(() => {
    list.current?.querySelector<HTMLElement>(`[data-index="${active}"]`)?.scrollIntoView({ block: "nearest" });
  }, [active]);

  function onKey(e: React.KeyboardEvent): void {
    if (e.key === "Escape") { e.preventDefault(); onClose(); }
    else if (e.key === "ArrowDown") { e.preventDefault(); setActive((i) => Math.min(shown.length - 1, i + 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setActive((i) => Math.max(0, i - 1)); }
    else if (e.key === "Enter") {
      e.preventDefault();
      const c = shown[active];
      if (c && !c.disabled) onPick(c.value);
    } else if (e.key === "Tab") onClose();
  }

  const below = window.innerHeight - rect.bottom - EDGE;
  const up = below < Math.min(MAX_LIST, 200) && rect.top > below;
  const height = Math.min(MAX_LIST, up ? rect.top - EDGE : below);
  const width = Math.max(rect.width, 200);
  const left = Math.min(rect.left, window.innerWidth - width - EDGE);
  const style: React.CSSProperties = up
    ? { left, width, bottom: window.innerHeight - rect.top + 4, maxHeight: height }
    : { left, width, top: rect.bottom + 4, maxHeight: height };

  return createPortal(
    <div
      ref={box}
      style={style}
      onKeyDown={onKey}
      className="fixed z-[90] flex flex-col overflow-hidden rounded-control border border-line bg-card text-sm shadow-lg"
    >
      {choices.length > SEARCH_FROM && (
        <div className="relative border-b border-line p-1.5">
          <Search aria-hidden className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-soft" />
          <input
            autoFocus
            aria-label={t("common.search")}
            placeholder={t("common.search")}
            value={query}
            onChange={(e) => { setQuery(e.target.value); setActive(0); }}
            className="h-9 w-full rounded-control bg-paper pl-8 pr-2 text-sm text-ink placeholder:text-soft focus:outline-none"
          />
        </div>
      )}
      <ul ref={list} role="listbox" aria-label={label} tabIndex={-1} autoFocus={choices.length <= SEARCH_FROM} className="overflow-y-auto p-1 focus:outline-none">
        {shown.length === 0 && <li className="px-3 py-2 text-soft">{t("common.noResults")}</li>}
        {shown.map((c, i) => (
          <li
            key={c.value}
            data-index={i}
            role="option"
            aria-selected={c.value === current}
            aria-disabled={c.disabled || undefined}
            onMouseEnter={() => setActive(i)}
            onMouseDown={(e) => { e.preventDefault(); if (!c.disabled) onPick(c.value); }}
            className={cn(
              "flex min-h-9 cursor-pointer items-center gap-2 rounded-[5px] px-2.5 py-1.5",
              i === active && "bg-paper",
              c.value === current && "font-semibold",
              c.disabled && "cursor-not-allowed opacity-50",
            )}
          >
            <span className="min-w-0 flex-1 truncate">{c.label}</span>
            {c.value === current && <Check aria-hidden className="size-4 shrink-0 text-forest" />}
          </li>
        ))}
      </ul>
    </div>,
    document.body,
  );
}
