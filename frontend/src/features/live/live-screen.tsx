"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { t, tf } from "@/lib/i18n";
import { useCameras } from "@/features/cameras/queries";
import { useLive, useProblems, useZoneStates } from "@/features/today/queries";
import { useAuth } from "@/stores/auth";
import { columnsFor, defaultMode, DEFAULT_GRID, DETECTION_PERMISSION, GRID_SIZES, pageCount, pageOf, type GridSize, type ViewMode } from "./layout";
import { VideoTile } from "./video-tile";
import { DetectionTile } from "./detection-tile";
import { ActivityFeed, useActivityFeed } from "./activity-feed";

const COLUMNS: Record<number, string> = { 1: "grid-cols-1", 2: "grid-cols-2", 3: "grid-cols-3" };
const RTSP_KIND = "rtsp";

export function LiveScreen() {
  const cameras = useCameras();
  const zones = useZoneStates();
  const problems = useProblems();
  useLive();
  const permissions = useAuth((a) => a.user?.permissions ?? []);
  const canDetect = permissions.includes(DETECTION_PERMISSION);
  const [chosen, setChosen] = useState<ViewMode | null>(null);
  const mode = canDetect ? (chosen ?? defaultMode(permissions)) : "video";
  const feed = useActivityFeed(zones.data?.zones, problems.data);
  const [size, setSize] = useState<GridSize>(DEFAULT_GRID);
  const [page, setPage] = useState(0);

  const watched = (cameras.data ?? []).filter((c) => c.enabled && c.source_kind === RTSP_KIND);
  const pages = pageCount(watched.length, size);
  const shown = pageOf(watched, size, Math.min(page, pages - 1));
  return (
    <>
      <h1 className="mb-3.5 text-[25px] font-semibold tracking-tight">{t("live.title")}</h1>
      <div role="group" aria-label={t("live.grid")} className="mb-3 flex flex-wrap items-center gap-2">
        {GRID_SIZES.map((n) => (
          <Button key={n} aria-pressed={n === size} onClick={() => { setSize(n); setPage(0); }}>
            {tf("live.gridOption", { count: n })}
          </Button>
        ))}
        {canDetect && (
          <span role="group" aria-label={t("live.viewMode")} className="flex gap-2">
            {(["detection", "video"] as const).map((m) => (
              <Button key={m} aria-pressed={m === mode} onClick={() => setChosen(m)}>{t(`live.${m}`)}</Button>
            ))}
          </span>
        )}
        {pages > 1 && (
          <>
            <Button disabled={page === 0} onClick={() => setPage(page - 1)}>{t("live.prev")}</Button>
            <span>{tf("live.page", { page: page + 1, pages })}</span>
            <Button disabled={page >= pages - 1} onClick={() => setPage(page + 1)}>{t("live.next")}</Button>
          </>
        )}
      </div>
      {cameras.isPending && <p>{t("live.loading")}</p>}
      {cameras.isError && (
        <p role="alert">
          {t("live.error")} <Button onClick={() => void cameras.refetch()}>{t("live.retry")}</Button>
        </p>
      )}
      {cameras.isSuccess && watched.length === 0 && (
        <p><b>{t("live.emptyTitle")}</b> {t("live.emptyNext")}</p>
      )}
      <div className="grid gap-3 lg:grid-cols-[1fr_20rem]">
        <div className={`grid gap-3 ${COLUMNS[columnsFor(size)]}`}>
          {shown.map((camera) =>
            mode === "detection" ? (
              <DetectionTile key={camera.id} id={camera.id} name={camera.name} />
            ) : (
              <VideoTile
                key={camera.id}
                id={camera.id}
                name={camera.name}
                zones={(zones.data?.zones ?? []).filter((z) => z.camera_id === camera.id)}
              />
            ),
          )}
        </div>
        <ActivityFeed lines={feed} />
      </div>
    </>
  );
}
