"use client";

import { Loading } from "@/components/ui/loading";
import Link from "next/link";
import { Maximize2, X } from "lucide-react";
import { useEffect, useState } from "react";
import { Info } from "@/components/info";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Segmented } from "@/components/ui/segmented";
import { t, tf } from "@/lib/i18n";
import { zonesOf } from "@/features/cameras/health";
import { useCameras } from "@/features/cameras/queries";
import type { Camera } from "@/features/cameras/types";
import { useProblems, useZoneStates } from "@/features/today/queries";
import type { ZoneState } from "@/features/today/types";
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
import { CameraStrip, StepButtons, useIsPhone } from "./camera-strip";

const COLUMNS: Record<number, string> = { 1: "grid-cols-1", 2: "grid-cols-2", 3: "grid-cols-2 xl:grid-cols-3" };
const RTSP_KIND = "rtsp";

function Tile({ camera, mode, zones }: { camera: Camera; mode: ViewMode; zones: ZoneState[] }) {
  const own = zones.filter((z) => z.camera_id === camera.id);
  return mode === "detection" ? (
    <DetectionTile id={camera.id} name={camera.name} zones={own} />
  ) : (
    <VideoTile id={camera.id} name={camera.name} zones={own} />
  );
}

/** A grey tile for a camera that is switched off, with a way to switch it on. */
export function OffTile({ name }: { name: string }) {
  return (
    <div className="flex aspect-video flex-col items-center justify-center gap-1 rounded-card border border-dashed border-line bg-card text-soft">
      <b className="text-ink">{name}</b>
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
      className="absolute right-1.5 top-1.5 z-10 rounded-full bg-short px-2.5 py-0.5 text-xs font-semibold text-on-short"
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
    <div role="dialog" aria-label={camera.name} className="fixed inset-0 z-50 flex flex-col gap-3 bg-black/95 p-4">
      <div className="flex justify-end">
        <Button onClick={onClose} className="gap-1.5"><X aria-hidden className="size-4" />{t("live.close")}</Button>
      </div>
      <div className="mx-auto w-full max-w-[calc((100vh-6rem)*16/9)]">
        <Tile camera={camera} mode={mode} zones={zones} />
      </div>
    </div>
  );
}

function GridTile({ camera, mode, zones, showNoZone, onOpen }: { camera: Camera; mode: ViewMode; zones: ZoneState[]; showNoZone: boolean; onOpen: () => void }) {
  return (
    <div className="group relative">
      <Tile camera={camera} mode={mode} zones={zones} />
      <button
        type="button"
        aria-label={tf("live.openBig", { name: camera.name })}
        onClick={onOpen}
        className="absolute bottom-1.5 right-1.5 z-10 flex size-11 items-center justify-center rounded-full bg-black/55 text-white opacity-80 backdrop-blur-sm hover:opacity-100"
      >
        <Maximize2 aria-hidden className="size-4" />
      </button>
      {showNoZone && <NoZoneChip />}
    </div>
  );
}

export function LiveScreen() {
  const cameras = useCameras();
  const zones = useZoneStates();
  const problems = useProblems();
  const rules = useRules();
  const phone = useIsPhone();
  const permissions = useAuth((a) => a.user?.permissions ?? []);
  const canDetect = permissions.includes(DETECTION_PERMISSION);
  const [chosen, setChosen] = useState<ViewMode | null>(null);
  const mode: ViewMode = canDetect ? (chosen ?? defaultMode(permissions)) : "video";
  const zoneList = zones.data?.zones ?? [];
  const feed = useActivityFeed(zones.data?.zones, problems.data, rules);
  const [choice, setChoice] = useState<GridChoice>(DEFAULT_GRID);
  const [page, setPage] = useState(0);
  const [open, setOpen] = useState<string | null>(null);
  const [picked, setPicked] = useState<string | null>(null);

  const real = (cameras.data ?? []).filter((c) => c.source_kind === RTSP_KIND);
  const watched = real.filter((c) => c.enabled);
  const switchedOff = real.filter((c) => !c.enabled);
  const size = resolveGrid(choice, watched.length);
  const pages = pageCount(watched.length, size);
  const shown = pageOf(watched, size, Math.min(page, pages - 1));
  const opened = watched.find((c) => c.id === open);
  const index = Math.max(0, watched.findIndex((c) => c.id === picked));
  const current = watched[index];
  const noZone = (c: Camera): boolean => zones.isSuccess && zonesOf(c.id, zoneList).length === 0;

  const modeToggle = canDetect && (
    <span className="flex items-center gap-1.5">
      <Segmented
        label={t("live.viewMode")}
        value={mode}
        onChange={setChosen}
        options={(["detection", "video"] as const).map((m) => ({ value: m, label: t(`live.${m}`) }))}
      />
      <Info text={t(mode === "detection" ? "live.detectionInfo" : "live.videoInfo")} />
    </span>
  );
  const gridToggle = !phone && (
    <Segmented
      label={t("live.grid")}
      value={choice}
      onChange={(n) => { setChoice(n); setPage(0); }}
      options={GRID_CHOICES.map((n) => ({ value: n, label: n === "auto" ? t("live.gridAuto") : String(n) }))}
    />
  );

  return (
    <>
      <PageHeader title={t("live.title")} sub={tf("live.watching", { count: watched.length })} actions={<>{modeToggle}{gridToggle}</>} />
      {cameras.isPending && <Loading label={t("live.loading")} />}
      {cameras.isError && (
        <p role="alert">
          {t("live.error")} <Button onClick={() => void cameras.refetch()}>{t("live.retry")}</Button>
        </p>
      )}
      {cameras.isSuccess && watched.length === 0 && (
        <p><b>{t("live.emptyTitle")}</b> {t("live.emptyNext")}</p>
      )}
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_21rem]">
        {phone ? (
          <div className="flex min-w-0 flex-col gap-3">
            <CameraStrip cameras={watched} zones={zoneList} selected={current?.id ?? null} onSelect={setPicked} />
            {current && (
              <div className="relative">
                <Tile key={current.id} camera={current} mode={mode} zones={zoneList} />
                <StepButtons index={index} total={watched.length} onStep={(i) => setPicked(watched[i].id)} />
                {noZone(current) && <NoZoneChip />}
              </div>
            )}
          </div>
        ) : (
          <div className="flex min-w-0 flex-col gap-3">
            <div className={`grid content-start gap-3 ${COLUMNS[columnsFor(size)]}`}>
              {shown.map((camera) => (
                <GridTile key={camera.id} camera={camera} mode={mode} zones={zoneList} showNoZone={noZone(camera)} onOpen={() => setOpen(camera.id)} />
              ))}
              {switchedOff.map((c) => <OffTile key={c.id} name={c.name} />)}
            </div>
            {pages > 1 && (
              <div className="flex items-center gap-2">
                <Button disabled={page === 0} onClick={() => setPage(page - 1)}>{t("live.prev")}</Button>
                <span className="text-sm text-soft">{tf("live.page", { page: page + 1, pages })}</span>
                <Button disabled={page >= pages - 1} onClick={() => setPage(page + 1)}>{t("live.next")}</Button>
              </div>
            )}
          </div>
        )}
        <ActivityFeed lines={feed} zones={zoneList} rules={rules} incidents={problems.data} />
      </div>
      {opened && <FullScreen camera={opened} mode={mode} zones={zoneList} onClose={() => setOpen(null)} />}
    </>
  );
}
