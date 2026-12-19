import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import en from "@/lang/en.json";
import type { ZoneState } from "@/features/today/types";
import { columnsFor, GRID_SIZES, h265Blocked, pageCount, pageOf } from "./layout";
import { ZoneOverlay } from "./zone-overlay";

const HEVC = 'video/mp4; codecs="hvc1.1.6.L120.90"';
const AVC = 'video/mp4; codecs="avc1.640029"';

describe("H.265 message", () => {
  it("blocks H.265 when the browser cannot play it", () => expect(h265Blocked(HEVC, () => false)).toBe(true));
  it("lets H.265 through when the browser can", () => expect(h265Blocked(HEVC, () => true)).toBe(false));
  it("never blocks H.264", () => expect(h265Blocked(AVC, () => false)).toBe(false));
  it("asks for H.264 and changes no camera setting", () => {
    expect(en.live.needsH264).toContain("H.264");
    expect(en.live.needsH264).toContain("Ask your installer");
    expect(en.live.needsH264).not.toContain("\u2014");
  });
});

describe("grid layouts", () => {
  it("offers 1, 4 and 9 with 1, 2 and 3 columns", () => {
    expect([...GRID_SIZES]).toEqual([1, 4, 9]);
    expect(GRID_SIZES.map(columnsFor)).toEqual([1, 2, 3]);
  });
  it("pages the cameras", () => {
    const cams = Array.from({ length: 10 }, (_, i) => i);
    expect(pageCount(10, 4)).toBe(3);
    expect(pageCount(0, 9)).toBe(1);
    expect(pageOf(cams, 4, 2)).toEqual([8, 9]);
  });
});

describe("zone overlay", () => {
  it("draws the outline with the state in words", () => {
    const zone = {
      zone_key: "z1", name: "Boiler", min_people: 1, max_people: null, camera_id: "c1", state: "empty",
      since: null, periods: [], polygon: [{ x: 0.1, y: 0.2 }, { x: 0.5, y: 0.2 }, { x: 0.5, y: 0.8 }],
    } as ZoneState;
    const html = renderToStaticMarkup(<ZoneOverlay zones={[zone]} />);
    expect(html).toContain('points="10,20 50,20 50,80"');
    expect(html).toContain("Boiler: Empty");
  });
});
