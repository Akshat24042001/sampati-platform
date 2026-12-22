"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

const TIP_WIDTH = 240;
const GAP = 6;
const EDGE = 8;
/** Below this much room under the "i", the tip opens above it instead. */
const ROOM_BELOW = 120;

interface Place {
  left: number;
  top: number;
  above: boolean;
}

/**
 * A small "i" that shows a short explanation on hover, tap or keyboard focus.
 * The tip is drawn on top of the whole page, so no card, list or dropdown can cut it off.
 */
export function Info({ text }: { text: string }) {
  const ref = useRef<HTMLSpanElement>(null);
  const [place, setPlace] = useState<Place | null>(null);

  const show = useCallback(() => {
    const el = ref.current;
    if (!el) return;
    const r = el.getBoundingClientRect();
    const width = Math.min(TIP_WIDTH, window.innerWidth - 2 * EDGE);
    const left = Math.min(Math.max(EDGE, r.left + r.width / 2 - width / 2), window.innerWidth - width - EDGE);
    const above = window.innerHeight - r.bottom < ROOM_BELOW;
    setPlace({ left, top: above ? r.top - GAP : r.bottom + GAP, above });
  }, []);
  const hide = useCallback(() => setPlace(null), []);

  useEffect(() => {
    if (!place) return;
    window.addEventListener("scroll", hide, true);
    window.addEventListener("resize", hide);
    return () => {
      window.removeEventListener("scroll", hide, true);
      window.removeEventListener("resize", hide);
    };
  }, [place, hide]);

  return (
    <>
      <span
        ref={ref}
        tabIndex={0}
        role="img"
        aria-label={text}
        onMouseEnter={show}
        onMouseLeave={hide}
        onFocus={show}
        onBlur={hide}
        onClick={(e) => { e.preventDefault(); e.stopPropagation(); if (place) hide(); else show(); }}
        className="relative inline-flex size-5 shrink-0 cursor-help items-center justify-center rounded-full border border-line text-[11px] font-semibold text-soft before:absolute before:-inset-2.5 before:content-[''] hover:border-line-strong hover:text-ink"
      >
        i
      </span>
      {place &&
        createPortal(
          <span
            role="tooltip"
            style={{ left: place.left, top: place.top, width: Math.min(TIP_WIDTH, window.innerWidth - 2 * EDGE) }}
            className={`pointer-events-none fixed z-[100] rounded-control bg-ink px-2.5 py-2 text-[13px] font-normal leading-snug text-white shadow-lg ${place.above ? "-translate-y-full" : ""}`}
          >
            {text}
          </span>,
          document.body,
        )}
    </>
  );
}
