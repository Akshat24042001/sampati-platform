"use client";

import { useRef, useState } from "react";
import { t, tf } from "@/lib/i18n";
import { addCorner, moveCorner, toFraction, type Point } from "./editor";

const PERCENT = 100;
const DOT_RADIUS = 0.5;

interface Props {
  pictureUrl: string | null;
  /** Corners of the zone being drawn. */
  polygon: Point[];
  /** Zones already saved, drawn as plain outlines. */
  others: Point[][];
  feet: Point[];
  onChange: (polygon: Point[]) => void;
}

const asPoints = (polygon: Point[]): string => polygon.map((p) => `${p.x * PERCENT},${p.y * PERCENT}`).join(" ");

/** The frozen picture with the zone on top. Click to add a corner, drag a corner to move it. */
export function ZoneCanvas({ pictureUrl, polygon, others, feet, onChange }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const [dragging, setDragging] = useState<number | null>(null);

  function fraction(clientX: number, clientY: number): Point {
    const rect = box.current?.getBoundingClientRect() ?? { left: 0, top: 0, width: 1, height: 1 };
    return toFraction(rect, clientX, clientY);
  }

  return (
    <div
      ref={box}
      data-testid="zone-canvas"
      className="relative aspect-video w-full cursor-crosshair touch-none select-none overflow-hidden rounded-control bg-black"
      onClick={(e) => {
        if (dragging === null && e.target === e.currentTarget) onChange(addCorner(polygon, fraction(e.clientX, e.clientY)));
      }}
      onPointerMove={(e) => {
        if (dragging !== null) onChange(moveCorner(polygon, dragging, fraction(e.clientX, e.clientY)));
      }}
      onPointerUp={() => setDragging(null)}
      onPointerCancel={() => setDragging(null)}
    >
      {pictureUrl ? (
        // A frozen picture from the camera, so a plain img is right here.
        // eslint-disable-next-line @next/next/no-img-element
        <img src={pictureUrl} alt={t("zones.pictureAlt")} className="pointer-events-none h-full w-full object-fill" />
      ) : null}
      <svg className="pointer-events-none absolute inset-0 h-full w-full" viewBox="0 0 100 100" preserveAspectRatio="none">
        {others.map((shape, i) => (
          <polygon key={i} points={asPoints(shape)} fill="none" className="stroke-unknown" strokeWidth={0.4} />
        ))}
        {feet.map((p, i) => (
          <circle key={i} cx={p.x * PERCENT} cy={p.y * PERCENT} r={DOT_RADIUS} className="fill-short" opacity={0.7} />
        ))}
        {polygon.length >= 2 ? (
          <polygon points={asPoints(polygon)} className="fill-ok/20 stroke-ok" strokeWidth={0.6} />
        ) : null}
      </svg>
      {polygon.map((p, i) => (
        <button
          key={i}
          type="button"
          aria-label={tf("zones.corner", { n: i + 1 })}
          className="absolute flex size-11 -translate-x-1/2 -translate-y-1/2 cursor-move touch-none items-center justify-center"
          style={{ left: `${p.x * PERCENT}%`, top: `${p.y * PERCENT}%` }}
          onPointerDown={(e) => {
            e.stopPropagation();
            e.currentTarget.setPointerCapture?.(e.pointerId);
            setDragging(i);
          }}
          onClick={(e) => e.stopPropagation()}
        >
          <span aria-hidden className="size-4 rounded-full border-2 border-white bg-ok" />
        </button>
      ))}
    </div>
  );
}
