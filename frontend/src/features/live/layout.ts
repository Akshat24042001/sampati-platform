/** Grid sizes the Live screen offers, and the pure helpers behind them. */
export const GRID_SIZES = [1, 4, 9] as const;
export type GridSize = (typeof GRID_SIZES)[number];
export type GridChoice = "auto" | GridSize;
export const GRID_CHOICES: readonly GridChoice[] = ["auto", ...GRID_SIZES];
export const DEFAULT_GRID: GridChoice = "auto";

const AUTO_SMALL = 4;

/** Auto: 1 camera fills the width, 2 to 4 make 2x2, more make 3x3. */
export function resolveGrid(choice: GridChoice, cameras: number): GridSize {
  if (choice !== "auto") return choice;
  if (cameras <= 1) return 1;
  return cameras <= AUTO_SMALL ? 4 : 9;
}

/** Columns for a grid: 1 -> 1, 4 -> 2, 9 -> 3. */
export function columnsFor(size: GridSize): number {
  return Math.round(Math.sqrt(size));
}

export function pageCount(total: number, size: GridSize): number {
  return Math.max(1, Math.ceil(total / size));
}

/** The cameras shown on one page (page numbers start at 0). */
export function pageOf<T>(items: T[], size: GridSize, page: number): T[] {
  return items.slice(page * size, page * size + size);
}

const HEVC_PREFIXES = ["hvc1", "hev1"];

/** True when the stream is H.265 and this browser cannot play it. `mime` is go2rtc's `video/mp4; codecs="..."`. */
export function h265Blocked(mime: string, isSupported: (mime: string) => boolean): boolean {
  const lower = mime.toLowerCase();
  return HEVC_PREFIXES.some((p) => lower.includes(p)) && !isSupported(mime);
}

export function mseSupported(): boolean {
  return typeof MediaSource !== "undefined";
}

export function browserSupports(mime: string): boolean {
  return mseSupported() && MediaSource.isTypeSupported(mime);
}

export type ViewMode = "detection" | "video";
export const DETECTION_PERMISSION = "cameras.detection_view";

/** Detection view is the default for people who may see it; everyone else sees plain video. */
export function defaultMode(permissions: readonly string[]): ViewMode {
  return permissions.includes(DETECTION_PERMISSION) ? "detection" : "video";
}

/** A frame is shown only when the API says it is fresh. Unknown yet is "checking", never an old picture. */
export type DetectionState = "checking" | "showing" | "cantSee";

export function detectionState(status: { fresh: boolean } | undefined, failed: boolean): DetectionState {
  if (failed) return "cantSee";
  if (!status) return "checking";
  return status.fresh ? "showing" : "cantSee";
}
