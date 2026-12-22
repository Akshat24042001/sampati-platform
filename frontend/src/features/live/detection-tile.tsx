"use client";

import { useQuery } from "@tanstack/react-query";
import { api, API_BASE } from "@/lib/api";
import { t, tf } from "@/lib/i18n";
import { useAuth } from "@/stores/auth";
import type { components } from "@/lib/api-types";
import { detectionState, type DetectionState } from "./layout";

type DetectionStatus = components["schemas"]["DetectionStatus"];

/** How often a tile asks whether its picture is still fresh. The pictures themselves are pushed. */
export const STATUS_REFETCH_MS = 3000;

async function fetchStatus(id: string): Promise<DetectionStatus> {
  const result = await api<DetectionStatus>(`/cameras/${id}/detection/status`);
  if (!result.ok) throw new Error(result.error);
  return result.data;
}

export function DetectionTileView({
  name,
  state,
  src,
  age,
}: {
  name: string;
  state: DetectionState;
  src: string | null;
  age: number | null;
}) {
  return (
    <figure className="relative aspect-video overflow-hidden rounded-card bg-tile">
      {state === "showing" && src && (
        // A live picture that updates by itself; there is nothing to optimise here.
        // eslint-disable-next-line @next/next/no-img-element
        <img src={src} alt={tf("live.detectionAlt", { name })} className="h-full w-full object-contain" />
      )}
      {state === "checking" && <p role="status" className="absolute inset-x-2 top-8 text-sm text-white">{t("live.connecting")}</p>}
      {state === "cantSee" && (
        <p role="status" className="absolute inset-0 flex items-center justify-center p-3 text-center text-sm text-white">
          {t("live.detectionStale")}
        </p>
      )}
      <figcaption className="absolute left-1 top-1 max-w-[calc(100%-0.5rem)] truncate whitespace-nowrap rounded-card bg-tile/60 px-1.5 py-0.5 text-xs text-white">
        {name}
        {state === "showing" && age !== null && ` - ${tf("live.checkedAgo", { seconds: Math.round(age) })}`}
      </figcaption>
    </figure>
  );
}

/** One camera's Detection view: the frame the model checked, boxes burnt in, pushed as it changes. */
export function DetectionTile({ id, name }: { id: string; name: string }) {
  const token = useAuth((s) => s.accessToken);
  const status = useQuery({
    queryKey: ["detection", id],
    queryFn: () => fetchStatus(id),
    refetchInterval: STATUS_REFETCH_MS,
    enabled: token !== null,
  });
  const state = detectionState(status.data, status.isError);
  const src = token ? `${API_BASE}/cameras/${id}/detection/stream?token=${encodeURIComponent(token)}` : null;
  return <DetectionTileView name={name} state={state} src={src} age={status.data?.age_seconds ?? null} />;
}
