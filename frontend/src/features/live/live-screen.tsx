"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { t, tf } from "@/lib/i18n";
import { useCameras } from "@/features/cameras/queries";
import { useZoneStates } from "@/features/today/queries";
import { columnsFor, DEFAULT_GRID, GRID_SIZES, pageCount, pageOf, type GridSize } from "./layout";
import { VideoTile } from "./video-tile";

const COLUMNS: Record<number, string> = { 1: "grid-cols-1", 2: "grid-cols-2", 3: "grid-cols-3" };
const RTSP_KIND = "rtsp";

export function LiveScreen() {
  const cameras = useCameras();
  const zones = useZoneStates();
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
      <div className={`grid gap-3 ${COLUMNS[columnsFor(size)]}`}>
        {shown.map((camera) => (
          <VideoTile
            key={camera.id}
            id={camera.id}
            name={camera.name}
            zones={(zones.data?.zones ?? []).filter((z) => z.camera_id === camera.id)}
          />
        ))}
      </div>
    </>
  );
}
