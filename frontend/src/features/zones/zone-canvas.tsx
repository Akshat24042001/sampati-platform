"use client";

import { useRef, useState } from "react";
import { Check, Undo2, X } from "lucide-react";
import { t, tf } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { Loading } from "@/components/ui/loading";
import { addCorner, closesShape, labelSpot, MIN_CORNERS, moveCorner, PERCENT, toFraction, zoneTone, type Point, type Zone, type ZoneTone } from "./editor";

const DOT_RADIUS = 0.6;
const OUTLINE_PX = 2;
const EDIT_OUTLINE_PX = 3;

const HATCH_ID = "zone-ignore-hatch";
const HATCH_SIZE = 2;

/** One neutral colour for every area, red where nobody is allowed, hatched grey for ignored areas (D51). */
export const SHAPE_CLASS: Record<ZoneTone, string> = {
  normal: "fill-forest/15 stroke-forest",
  nobody: "fill-bad/15 stroke-bad",
  ignore: `fill-[url(#${HATCH_ID})] stroke-soft`,
};
export const CHIP_CLASS: Record<ZoneTone, string> = {
  normal: "bg-forest text-on-forest",
  nobody: "bg-bad text-white",
  ignore: "bg-soft text-white",
};
const LINE_CLASS: Record<ZoneTone, string> = { normal: "stroke-forest", nobody: "stroke-bad", ignore: "stroke-soft" };

interface Props {
  pictureUrl: string | null;
  /** True while the camera's picture is being fetched (it can take a few seconds). */
  pictureLoading?: boolean;
  /** Saved zones of this camera. The one being edited is drawn from `polygon` instead. */
  zones: Zone[];
  /** Zone ids where a rule says nobody is allowed; drawn with a red outline. */
  nobody?: Set<string>;
  /** The zone open in the form, or null. Others dim while one is open. */
  selectedId: string | null;
  /** Corners of the shape being drawn or edited. Empty when nothing is open. */
  polygon: Point[];
  /** Colour of the shape being drawn or edited. */
  tone: ZoneTone;
  /** True while adding corners with clicks. */
  drawing: boolean;
  feet: Point[];
  onSelect?: (zone: Zone) => void;
  onChange: (polygon: Point[]) => void;
  /** Close the shape: Finish, a double-click or a click on the first corner. */
  onFinish?: () => void;
  /** While drawing: the toolbar on the picture shows Undo last corner and Cancel. */
  onUndo?: () => void;
  onCancel?: () => void;
}

/** The drawing toolbar, on the picture itself so it works the same on a phone. */
function DrawBar({ corners, onUndo, onFinish, onCancel }: { corners: number; onUndo?: () => void; onFinish?: () => void; onCancel?: () => void }) {
  const btn = "inline-flex min-h-9 items-center gap-1 rounded-control px-2.5 text-sm font-medium disabled:cursor-not-allowed disabled:opacity-50";
  return (
    <div role="toolbar" aria-label={t("zones.step1")} className="absolute inset-x-2 bottom-2 flex flex-wrap items-center gap-2 rounded-card bg-ink/85 px-3 py-2 text-white shadow-card" onClick={(e) => e.stopPropagation()}>
      <span className="min-w-0 flex-1 text-sm font-medium" aria-live="polite">
        {corners < MIN_CORNERS ? tf("zones.drawToolbar", { n: corners + 1, min: MIN_CORNERS }) : tf("zones.drawEnough", { count: corners })}
      </span>
      <button type="button" className={cn(btn, "hover:bg-white/15")} disabled={corners === 0} onClick={onUndo}>
        <Undo2 className="size-4" aria-hidden />
        {t("zones.undoCorner")}
      </button>
      <button type="button" className={cn(btn, "hover:bg-white/15")} onClick={onCancel}>
        <X className="size-4" aria-hidden />
        {t("zones.cancel")}
      </button>
      <button type="button" className={cn(btn, "bg-white text-ink")} disabled={corners < MIN_CORNERS} onClick={onFinish}>
        <Check className="size-4" aria-hidden />
        {t("zones.finish")}
      </button>
    </div>
  );
}

const asPoints = (polygon: Point[]): string => polygon.map((p) => `${p.x * PERCENT},${p.y * PERCENT}`).join(" ");
const at = (p: Point) => ({ left: `${p.x * PERCENT}%`, top: `${p.y * PERCENT}%` });

/** The frozen picture with every zone drawn on it. Tap a zone to open it, drag corners to change it. */
export function ZoneCanvas({ pictureUrl, pictureLoading = false, zones, nobody, selectedId, polygon, tone, drawing, feet, onSelect, onChange, onFinish, onUndo, onCancel }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const [dragging, setDragging] = useState<number | null>(null);
  const [hover, setHover] = useState<Point | null>(null);
  const open = drawing || selectedId !== null;
  const shown = zones.filter((z) => z.id !== selectedId);

  function fraction(clientX: number, clientY: number): Point {
    const rect = box.current?.getBoundingClientRect() ?? { left: 0, top: 0, width: 1, height: 1 };
    return toFraction(rect, clientX, clientY);
  }

  function click(clientX: number, clientY: number): void {
    if (!drawing || dragging !== null) return;
    const p = fraction(clientX, clientY);
    if (closesShape(polygon, p)) onFinish?.();
    else onChange(addCorner(polygon, p));
  }

  const last = polygon[polygon.length - 1];
  return (
    <div
      ref={box}
      data-testid="zone-canvas"
      className={cn("relative aspect-video w-full touch-none select-none overflow-hidden rounded-control bg-black", drawing && "cursor-crosshair")}
      onClick={(e) => click(e.clientX, e.clientY)}
      onDoubleClick={() => drawing && onFinish?.()}
      onPointerMove={(e) => {
        if (dragging !== null) onChange(moveCorner(polygon, dragging, fraction(e.clientX, e.clientY)));
        else if (drawing) setHover(fraction(e.clientX, e.clientY));
      }}
      onPointerLeave={() => setHover(null)}
      onPointerUp={() => setDragging(null)}
      onPointerCancel={() => setDragging(null)}
    >
      {pictureUrl ? (
        // A frozen picture from the camera, so a plain img is right here.
        // eslint-disable-next-line @next/next/no-img-element
        <img src={pictureUrl} alt={t("zones.pictureAlt")} className="pointer-events-none h-full w-full object-fill" />
      ) : null}
      {!pictureUrl && pictureLoading ? (
        <Loading label={t("zones.pictureLoading")} className="absolute inset-0 justify-center text-white" />
      ) : null}
      <svg className="pointer-events-none absolute inset-0 h-full w-full" viewBox="0 0 100 100" preserveAspectRatio="none">
        <defs>
          <pattern id={HATCH_ID} width={HATCH_SIZE} height={HATCH_SIZE} patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <line x1="0" y1="0" x2="0" y2={HATCH_SIZE} vectorEffect="non-scaling-stroke" strokeWidth={OUTLINE_PX} className="stroke-soft" opacity={0.7} />
          </pattern>
        </defs>
        {shown.map((z) => (
          <polygon
            key={z.id}
            points={asPoints(z.polygon)}
            vectorEffect="non-scaling-stroke"
            strokeWidth={OUTLINE_PX}
            className={cn(SHAPE_CLASS[zoneTone(z, nobody?.has(z.id) ?? false)], "transition-opacity", open && "opacity-40", !drawing && "pointer-events-auto cursor-pointer")}
            onClick={(e) => {
              e.stopPropagation();
              if (!drawing) onSelect?.(z);
            }}
          />
        ))}
        {feet.map((p, i) => (
          <circle key={i} cx={p.x * PERCENT} cy={p.y * PERCENT} r={DOT_RADIUS} className="fill-short" opacity={0.8} />
        ))}
        {!drawing && polygon.length >= 2 ? (
          <polygon points={asPoints(polygon)} vectorEffect="non-scaling-stroke" strokeWidth={EDIT_OUTLINE_PX} className={SHAPE_CLASS[tone]} />
        ) : null}
        {drawing && polygon.length >= 2 ? (
          <polyline points={asPoints(polygon)} vectorEffect="non-scaling-stroke" strokeWidth={EDIT_OUTLINE_PX} className={cn(SHAPE_CLASS[tone])} />
        ) : null}
        {drawing && last && hover ? (
          <line
            x1={last.x * PERCENT} y1={last.y * PERCENT} x2={hover.x * PERCENT} y2={hover.y * PERCENT}
            vectorEffect="non-scaling-stroke" strokeWidth={OUTLINE_PX} strokeDasharray="6 4" className={LINE_CLASS[tone]}
          />
        ) : null}
      </svg>
      {shown.map((z) => (
        <button
          key={z.id}
          type="button"
          disabled={drawing}
          style={at(labelSpot(z.polygon))}
          className={cn("absolute max-w-[40%] truncate rounded-full px-2 py-0.5 text-xs font-semibold shadow-card transition-opacity", CHIP_CLASS[zoneTone(z, nobody?.has(z.id) ?? false)], open && "opacity-60", drawing ? "pointer-events-none" : "cursor-pointer")}
          onClick={(e) => {
            e.stopPropagation();
            onSelect?.(z);
          }}
        >
          {z.name}
        </button>
      ))}
      {drawing ? <DrawBar corners={polygon.length} onUndo={onUndo} onFinish={onFinish} onCancel={onCancel} /> : null}
      {polygon.map((p, i) => (
        <button
          key={i}
          type="button"
          aria-label={tf("zones.corner", { n: i + 1 })}
          className="absolute flex size-11 -translate-x-1/2 -translate-y-1/2 cursor-move touch-none items-center justify-center"
          style={at(p)}
          onPointerDown={(e) => {
            e.stopPropagation();
            e.currentTarget.setPointerCapture?.(e.pointerId);
            setDragging(i);
          }}
          onClick={(e) => {
            e.stopPropagation();
            if (drawing && i === 0) onFinish?.();
          }}
        >
          <span aria-hidden className={cn("size-4 rounded-full border-2 border-white shadow-card", CHIP_CLASS[tone], drawing && i === 0 && "size-5")} />
        </button>
      ))}
    </div>
  );
}
