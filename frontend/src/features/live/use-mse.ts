"use client";

import { useEffect, useRef, useState, type RefObject } from "react";
import { API_BASE } from "@/lib/api";
import { useAuth } from "@/stores/auth";
import { browserSupports, h265Blocked } from "./layout";

export type TileStatus = "connecting" | "playing" | "lost" | "needsH264";

const RECONNECT_MS = 3000;
const KEEP_SECONDS = 10;
const LIVE_EDGE_SECONDS = 1.5;

function wsUrl(id: string, token: string): string {
  const scheme = window.location.protocol === "https:" ? "wss" : "ws";
  return `${scheme}://${window.location.host}${API_BASE}/cameras/${id}/live?token=${encodeURIComponent(token)}`;
}

/** Play one camera through the API's MSE relay into the video element. Reconnects after a drop. */
export function useMse(id: string, video: RefObject<HTMLVideoElement | null>): TileStatus {
  const token = useAuth((s) => s.accessToken);
  const [status, setStatus] = useState<TileStatus>("connecting");
  const retry = useRef(0);

  useEffect(() => {
    const el = video.current;
    if (!token || !el || typeof WebSocket === "undefined") return;
    let ws: WebSocket | null = null;
    let timer: number | undefined;
    let closed = false;

    function open(): void {
      if (closed || !el) return;
      setStatus("connecting");
      const media = new MediaSource();
      const queue: ArrayBuffer[] = [];
      let buffer: SourceBuffer | null = null;
      el.src = URL.createObjectURL(media);
      ws = new WebSocket(wsUrl(id, token as string));
      ws.binaryType = "arraybuffer";

      const pump = (): void => {
        if (!buffer || buffer.updating) return;
        const chunk = queue.shift();
        if (!chunk) return;
        try {
          buffer.appendBuffer(chunk);
        } catch {
          ws?.close();
          return;
        }
        const end = el.buffered.length ? el.buffered.end(el.buffered.length - 1) : 0;
        if (end - el.currentTime > LIVE_EDGE_SECONDS * 2) el.currentTime = end - LIVE_EDGE_SECONDS;
        if (el.buffered.length && end - el.buffered.start(0) > KEEP_SECONDS * 2) {
          // Drop old video only once the append above has finished.
          buffer.addEventListener("updateend", () => buffer?.remove(0, end - KEEP_SECONDS), { once: true });
        }
      };

      ws.onopen = () => ws?.send(JSON.stringify({ type: "mse" }));
      ws.onmessage = (event: MessageEvent<string | ArrayBuffer>) => {
        if (typeof event.data === "string") {
          const msg = JSON.parse(event.data) as { type: string; value?: string };
          if (msg.type !== "mse" || !msg.value) return;
          if (h265Blocked(msg.value, browserSupports)) {
            closed = true;
            ws?.close();
            setStatus("needsH264");
            return;
          }
          const mime = msg.value;
          media.addEventListener("sourceopen", () => undefined, { once: true });
          const attach = (): void => {
            buffer = media.addSourceBuffer(mime);
            buffer.mode = "segments";
            buffer.addEventListener("updateend", pump);
          };
          if (media.readyState === "open") attach();
          else media.addEventListener("sourceopen", attach, { once: true });
          return;
        }
        queue.push(event.data);
        pump();
        void el.play().catch(() => undefined);
        setStatus("playing");
        retry.current = 0;
      };
      ws.onclose = () => {
        if (closed) return;
        setStatus("lost");
        timer = window.setTimeout(open, RECONNECT_MS);
      };
    }

    open();
    return () => {
      closed = true;
      window.clearTimeout(timer);
      ws?.close();
      el.removeAttribute("src");
      el.load();
    };
  }, [id, token, video]);

  return status;
}
