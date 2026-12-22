"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Info } from "@/components/info";
import { Button } from "@/components/ui/button";
import { t, tf } from "@/lib/i18n";
import { zonesOf } from "@/features/cameras/health";
import { useCameras } from "@/features/cameras/queries";
import type { Camera } from "@/features/cameras/types";
import { useLive, useProblems, useZoneStates } from "@/features/today/queries";
import { useAuth } from "@/stores/auth";
import {
  columnsFor,
  defaultMode,
  DEFAULT_GRID,
  DETECTION_PERMISSION,
  GRID_CHOICES,
  pageCount,
  pageOf,
  resolveGrid,
  type GridChoice,
  type ViewMode,
} from "./layout";
import { VideoTile } from "./video-tile";
import { DetectionTile } from "./detection-tile";
import { ActivityFeed, useActivityFeed, useRules } from "./activity-feed";
import type { ZoneState } from "@/features/today/types";

const COLUMNS: Record<number, string> = { 1: "grid-cols-1", 2: "grid-cols-1 sm:grid-cols-2", 3: "grid-cols-1 sm:grid-cols-2 xl:grid-cols-3" };
const RTSP_KIND = "rtsp";

function Tile({ camera, mode, zones }: { camera: Camera; mode: ViewMode; zones: ZoneState[] }) {
  return mode === "detection" ? (
    <DetectionTile id={camera.id} name={camera.name} />
  ) : (
    <VideoTile id={camera.id} name={camera.name} zones={zones.filter((z) => z.camera_id === camera.id)} />
  );
}

/** A grey tile for a camera that is switched off, with a way to switch it on. */
export function OffTile({ name }: { name: string }) {
  return (
    <div className="flex aspect-video flex-col items-center justify-center gap-1 rounded-control bg-line text-soft">
      <b>{name}</b>
      <span className="flex items-center gap-1.5">
        {t("live.off")} <Info text={t("live.offInfo")} />
      </span>
      <Link href="/cameras/" className="text-sm font-semibold underline">{t("nav.cameras")}</Link>
    </div>
  );
}

/** Small chip on a tile when the camera has no zone yet. */
export function NoZoneChip() {
  return (
    <Link
      href="/zones/"
      title={t("live.noZoneInfo")}
      className="absolute right-1 top-1 z-10 rounded-control bg-short-text px-1.5 py-0.5 text-sm font-semibold text-white"
    >
      {t("live.noZone")}
    </Link>
  );
}

/** One camera filling the screen. Esc or the Close button goes back. */
function FullScreen({ camera, mode, zones, onClose }: { camera: Camera; mode: ViewMode; zones: ZoneState[]; onClose: () => void }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent): void => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div role="dialog" aria-label={camera.name} className="fixed inset-0 z-50 flex flex-col gap-3 bg-black/90 p-4">
      <div><Button onClick={onClose}>{t("live.close")}</Button></div>
      <div className="mx-auto w-full max-w-[calc((100vh-6rem)*16/9)]">
        <Tile camera={camera} mode={mode} zones={zones} />
      </div>
    </div>
  );
}

export function LiveScreen() {
  const cameras = useCameras();
  const zones = useZoneStates();
  const problems = useProblems();
  const rules = useRules();
  useLive();
  const permissions = useAuth((a) => a.user?.permissions ?? []);
  const canDetect = permissions.includes(DETECTION_PERMISSION);
  const [chosen, setChosen] = useState<ViewMode | null>(null);
  const mode: ViewMode = canDetect ? (chosen ?? defaultMode(permissions)) : "video";
  const zoneList = zones.data?.zones ?? [];
  const feed = useActivityFeed(zones.data?.zones, problems.data, rules);
  const [choice, setChoice] = useState<GridChoice>(DEFAULT_GRID);
  const [page, setPage] = useState(0);
  const [open, setOpen] = useState<string | null>(null);

  const real = (cameras.data ?? []).filter((c) => c.source_kind === RTSP_KIND);
  const watched = real.filter((c) => c.enabled);
  const switchedOff = real.filter((c) => !c.enabled);
  const size = resolveGrid(choice, watched.length);
  const pages = pageCount(watched.length, size);
  const shown = pageOf(watched, size, Math.min(page, pages - 1));
  const opened = watched.find((c) => c.id === open);
  return (
    <>
      <h1 className="mb-3.5 text-[25px] font-semibold tracking-tight">{t("live.title")}</h1>
      <div role="group" aria-label={t("live.grid")} className="mb-3 flex flex-wrap items-center gap-2">
        {GRID_CHOICES.map((n) => (
          <Button
            key={n}
            variant={n === choice ? "primary" : "default"}
            aria-pressed={n === choice}
            onClick={() => { setChoice(n); setPage(0); }}
          >
            {n === "auto" ? t("live.gridAuto") : tf("live.gridOption", { count: n })}
          </Button>
        ))}
        {canDetect && (
          <span role="group" aria-label={t("live.viewMode")} className="flex items-center gap-2">
            {(["detection", "video"] as const).map((m) => (
              <Button key={m} variant={m === mode ? "primary" : "default"} aria-pressed={m === mode} onClick={() => setChosen(m)}>
                {t(`live.${m}`)}
              </Button>
            ))}
            <Info text={t(mode === "detection" ? "live.detectionInfo" : "live.videoInfo")} />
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
      <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <div className={`grid content-start gap-3 ${COLUMNS[columnsFor(size)]}`}>
          {shown.map((camera) => (
            <div key={camera.id} className="relative">
              <div
                role="button"
                tabIndex={0}
                aria-label={tf("live.openBig", { name: camera.name })}
                className="cursor-pointer"
                onClick={() => setOpen(camera.id)}
                onKeyDown={(e) => { if (e.key === "Enter") setOpen(camera.id); }}
              >
                <Tile camera={camera} mode={mode} zones={zoneList} />
              </div>
              {zones.isSuccess && zonesOf(camera.id, zoneList).length === 0 && <NoZoneChip />}
            </div>
          ))}
          {switchedOff.map((c) => <OffTile key={c.id} name={c.name} />)}
        </div>
        <ActivityFeed lines={feed} zones={zoneList} rules={rules} incidents={problems.data} />
      </div>
      {opened && <FullScreen camera={opened} mode={mode} zones={zoneList} onClose={() => setOpen(null)} />}
    </>
  );
}
