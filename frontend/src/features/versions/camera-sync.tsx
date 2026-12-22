"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { t } from "@/lib/i18n";
import { NOTE_MS, START, nextSync, type SyncState, type VisionVersion } from "./sync";

const POLL_MS = 2_000;

async function fetchStatus(): Promise<VisionVersion> {
  const result = await api<VisionVersion>("/versions/vision");
  if (!result.ok) throw new Error(result.error);
  return result.data;
}

/** Small note after Publish: "Cameras updated" once vision runs the new version, or "not updated yet". */
export function CameraSync() {
  const { data, dataUpdatedAt } = useQuery({ queryKey: ["versions", "vision"], queryFn: fetchStatus, refetchInterval: POLL_MS });
  const [state, setState] = useState<SyncState>(START);
  const [seenAt, setSeenAt] = useState(0);
  if (data && dataUpdatedAt !== seenAt) {
    setSeenAt(dataUpdatedAt);
    setState(nextSync(state, data, dataUpdatedAt));
  }
  useEffect(() => {
    if (state.note !== "updated") return;
    const timer = window.setTimeout(() => setState(START), NOTE_MS);
    return () => window.clearTimeout(timer);
  }, [state.note]);
  if (!state.note) return null;
  const late = state.note === "late";
  return (
    <p role="status" className={`mb-3 rounded-control px-3 py-2 text-sm font-semibold ${late ? "bg-shortbg text-short-text" : "bg-okbg text-ok-text"}`}>
      {t(late ? "versions.notUpdated" : "versions.updated")}
    </p>
  );
}
