"use client";

import { useEffect, useRef, useState, type RefObject } from "react";
import { API_BASE } from "@/lib/api";
import { useAuth } from "@/stores/auth";
import type { DetectionState } from "./layout";

/** Pause between two pictures of one camera. Each picture is one short request, so tabs never wait. */
export const FRAME_GAP_MS = 350;
/** Pause after a failed request before trying again. */
export const FRAME_RETRY_MS = 2000;
const AGE_HEADER = "X-Frame-Age-Seconds";
const UNAVAILABLE = 503;

export interface Frame {
  state: DetectionState;
  src: string | null;
  age: number | null;
}

function sleep(ms: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve) => {
    const timer = window.setTimeout(resolve, ms);
    signal.addEventListener("abort", () => { window.clearTimeout(timer); resolve(); }, { once: true });
  });
}

/** True while the element is on screen and the browser tab is visible. Off-screen tiles fetch nothing. */
export function useOnScreen(ref: RefObject<Element | null>): boolean {
  const [inView, setInView] = useState(true);
  const [visible, setVisible] = useState(() => typeof document === "undefined" || !document.hidden);
  useEffect(() => {
    const onVisibility = (): void => setVisible(!document.hidden);
    document.addEventListener("visibilitychange", onVisibility);
    const el = ref.current;
    let observer: IntersectionObserver | null = null;
    if (el && typeof IntersectionObserver !== "undefined") {
      observer = new IntersectionObserver((entries) => setInView(entries.some((e) => e.isIntersecting)));
      observer.observe(el);
    }
    return () => {
      document.removeEventListener("visibilitychange", onVisibility);
      observer?.disconnect();
    };
  }, [ref]);
  return inView && visible;
}

/**
 * The newest checked picture of one camera, fetched one at a time while `active`.
 * A picture older than the camera's limit comes back as 503 and shows Can't see, never an old frame.
 */
export function useFrame(id: string, active: boolean): Frame {
  const token = useAuth((s) => s.accessToken);
  const [frame, setFrame] = useState<Frame>({ state: "checking", src: null, age: null });
  const current = useRef<string | null>(null);

  useEffect(() => {
    if (!token || !active) return;
    const stop = new AbortController();
    const show = (next: Frame): void => {
      const old = current.current;
      current.current = next.src;
      setFrame(next);
      if (old && old !== next.src) window.setTimeout(() => URL.revokeObjectURL(old), FRAME_GAP_MS);
    };
    async function loop(): Promise<void> {
      while (!stop.signal.aborted) {
        let wait = FRAME_GAP_MS;
        try {
          const res = await fetch(`${API_BASE}/cameras/${id}/detection`, {
            headers: { Authorization: `Bearer ${token}` },
            cache: "no-store",
            signal: stop.signal,
          });
          if (res.ok) {
            const url = URL.createObjectURL(await res.blob());
            if (stop.signal.aborted) { URL.revokeObjectURL(url); return; }
            show({ state: "showing", src: url, age: Number(res.headers.get(AGE_HEADER) ?? "0") });
          } else {
            if (res.status === UNAVAILABLE) show({ state: "cantSee", src: null, age: null });
            wait = FRAME_RETRY_MS;
          }
        } catch {
          if (stop.signal.aborted) return;
          show({ state: "cantSee", src: null, age: null });
          wait = FRAME_RETRY_MS;
        }
        await sleep(wait, stop.signal);
      }
    }
    void loop();
    return () => stop.abort();
  }, [id, token, active]);

  useEffect(() => () => { if (current.current) URL.revokeObjectURL(current.current); }, []);
  return frame;
}
