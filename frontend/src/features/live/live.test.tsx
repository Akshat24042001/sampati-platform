import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import en from "@/lang/en.json";
import type { ZoneState } from "@/features/today/types";
import { columnsFor, defaultMode, detectionState, GRID_SIZES, h265Blocked, pageCount, pageOf } from "./layout";
import { DetectionTileView } from "./detection-tile";
import { addLines, FEED_LIMIT, incidentLines, zoneLines } from "./feed";
import type { Incident } from "@/features/today/types";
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

function zone(state: ZoneState["state"], key = "z1"): ZoneState {
  return { zone_key: key, name: "Office floor", state, polygon: [], camera_id: "c1" } as unknown as ZoneState;
}

describe("detection toggle", () => {
  it("is on Detection for people with the permission and Video for the rest", () => {
    expect(defaultMode(["cameras.view", "cameras.detection_view"])).toBe("detection");
    expect(defaultMode(["cameras.view"])).toBe("video");
  });
});

describe("detection tile", () => {
  it("shows the picture only when it is fresh", () => {
    expect(detectionState({ fresh: true }, false)).toBe("showing");
    expect(detectionState(undefined, false)).toBe("checking");
  });
  it("says Can't see for an old frame and never renders the picture", () => {
    expect(detectionState({ fresh: false }, false)).toBe("cantSee");
    expect(detectionState(undefined, true)).toBe("cantSee");
    const html = renderToStaticMarkup(<DetectionTileView name="Gate" state="cantSee" src="/x" age={60} />);
    expect(html).toContain("Can&#x27;t see");
    expect(html).not.toContain("<img");
  });
  it("shows the picture and its age when fresh", () => {
    const html = renderToStaticMarkup(<DetectionTileView name="Gate" state="showing" src="/x" age={1.2} />);
    expect(html).toContain("<img");
    expect(html).toContain("checked 1 s ago");
  });
});

describe("activity feed", () => {
  const now = new Date(2026, 11, 20, 10, 2);
  it("writes plain lines for new and changed zones only", () => {
    expect(zoneLines(undefined, [zone("covered")], now)).toEqual(["10:02 Office floor: covered"]);
    expect(zoneLines([zone("covered")], [zone("covered")], now)).toEqual([]);
    expect(zoneLines([zone("covered")], [zone("empty")], now)).toEqual(["10:02 Office floor: empty"]);
    expect(zoneLines([zone("empty")], [zone("unknown")], now)).toEqual(["10:02 Office floor: can't see"]);
  });
  it("writes a line for a new incident once", () => {
    const incident = { id: "i1", subject_id: "z1", opened_at: new Date(2026, 11, 20, 10, 6).toISOString() } as Incident;
    expect(incidentLines(new Set(), [incident], [zone("empty")])).toEqual(["10:06 Incident opened: Office floor."]);
    expect(incidentLines(new Set(["i1"]), [incident], [zone("empty")])).toEqual([]);
  });
  it("keeps the newest on top and only the last 50", () => {
    const texts = Array.from({ length: FEED_LIMIT + 5 }, (_, i) => `line ${i}`);
    const lines = addLines([], texts, 0);
    expect(lines).toHaveLength(FEED_LIMIT);
    expect(lines[0]?.text).toBe(`line ${FEED_LIMIT + 4}`);
    expect(addLines(lines, ["newest"], 100)[0]?.text).toBe("newest");
  });
  it("uses no em dashes in screen text", () => {
    for (const text of [en.live.feedZone, en.live.feedIncident, en.live.detectionStale, en.live.checkedAgo]) {
      expect(text).not.toContain("\u2014");
    }
  });
});
