import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import en from "@/lang/en.json";
import type { ZoneState } from "@/features/today/types";
import { columnsFor, defaultMode, detectionState, GRID_CHOICES, GRID_SIZES, h265Blocked, pageCount, pageOf, resolveGrid } from "./layout";
import { DetectionTileView } from "./detection-tile";
import { addLines, FEED_LIMIT, incidentLines, ruleSeconds, secondsLeft, zoneLines, type Rule } from "./feed";
import { ActivityFeed, NowCards } from "./activity-feed";
import { renderToString } from "react-dom/server";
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
      since: null, periods: [], reconnecting: false, polygon: [{ x: 0.1, y: 0.2 }, { x: 0.5, y: 0.2 }, { x: 0.5, y: 0.8 }],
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

const RULE = {
  rule_key: "r1", name: "Nobody on the office floor", measure: "people_in_zone", zone_ids: ["z1"],
  compare: "lt", value: 1, for_seconds: 28, severity: "high",
} as Rule;

describe("auto layout", () => {
  it("is the default choice and sizes itself from the camera count", () => {
    expect(GRID_CHOICES[0]).toBe("auto");
    expect([0, 1, 2, 4, 5, 9].map((n) => resolveGrid("auto", n))).toEqual([1, 1, 4, 4, 9, 9]);
    expect(resolveGrid(4, 1)).toBe(4);
  });
});

describe("countdown", () => {
  const since = new Date(2026, 11, 20, 12, 32, 0).toISOString();
  const empty = { ...zone("empty"), since } as ZoneState;
  it("uses the rule seconds only while the zone is not fine", () => {
    expect(ruleSeconds([RULE], empty)).toBe(28);
    expect(ruleSeconds([RULE], zone("covered"))).toBeNull();
    expect(ruleSeconds([], empty)).toBeNull();
  });
  it("ticks down and stops at zero", () => {
    const start = new Date(since).getTime();
    expect(secondsLeft(28, since, start)).toBe(28);
    expect(secondsLeft(28, since, start + 10_000)).toBe(18);
    expect(secondsLeft(28, since, start + 60_000)).toBe(0);
  });
  it("shows the countdown in the Now card", () => {
    const html = renderToStaticMarkup(<NowCards zones={[empty]} rules={[RULE]} />);
    expect(html).toContain("Now");
    expect(html).toContain("Office floor");
    expect(html).toMatch(/Alert (in \d+ s|is due)/);
  });
});

describe("selected buttons", () => {
  it("the feed renders and the grid choices are named", () => {
    expect(en.live.gridAuto).toBe("Auto");
    expect(renderToStaticMarkup(<ActivityFeed lines={[{ id: 1, text: "10:02 Office floor: covered", at: 0 }]} zones={[]} rules={[]} />)).toContain("10:02 Office floor: covered");
  });
});

describe("activity feed", () => {
  const now = new Date(2026, 11, 20, 12, 31);
  const two = { ...zone("covered"), count: 2 } as ZoneState;
  it("writes people count, state and the alert countdown", () => {
    expect(zoneLines(undefined, [two], [RULE], now)).toEqual(["12:31 Office floor: 2 people, staffed"]);
    expect(zoneLines([two], [zone("empty")], [RULE], now)).toEqual(["12:31 Office floor: empty, alert in 28 s"]);
    expect(zoneLines([two], [two], [RULE], now)).toEqual([]);
    expect(zoneLines([zone("empty")], [zone("unknown")], [], now)).toEqual(["12:31 Office floor: can't see"]);
  });
  it("writes a line for a new incident once, named after its rule", () => {
    const incident = { id: "i1", rule_key: "r1", subject_id: "z1", opened_at: new Date(2026, 11, 20, 12, 33).toISOString() } as Incident;
    expect(incidentLines(new Set(), [incident], [RULE], [zone("empty")])).toEqual(["20 Dec, 12:33 Alert: Nobody on the office floor"]);
    expect(incidentLines(new Set(["i1"]), [incident], [RULE], [zone("empty")])).toEqual([]);
  });
  it("keeps the newest on top and only the last 50", () => {
    const entries = Array.from({ length: FEED_LIMIT + 5 }, (_, i) => ({ text: `line ${i}`, at: i }));
    const lines = addLines([], entries, 0);
    expect(lines).toHaveLength(FEED_LIMIT);
    expect(lines[0]?.text).toBe(`line ${FEED_LIMIT + 4}`);
    expect(addLines(lines, [{ text: "newest", at: 1000 }], 100)[0]?.text).toBe("newest");
  });
  it("puts an older alert below a newer zone line, in time order", () => {
    const alertAt = new Date("2026-12-20T07:00:00Z").getTime();
    const zoneAt = new Date("2026-12-20T07:21:00Z").getTime();
    const lines = addLines([], [{ text: "12:51 zone", at: zoneAt }, { text: "12:30 alert", at: alertAt }], 0);
    expect(lines.map((l) => l.text)).toEqual(["12:51 zone", "12:30 alert"]);
    const later = addLines(lines, [{ text: "12:52 covered", at: zoneAt + 60_000 }], 2);
    expect(later.map((l) => l.text)).toEqual(["12:52 covered", "12:51 zone", "12:30 alert"]);
  });
  it("uses no em dashes in screen text", () => {
    for (const text of [en.live.feedZone, en.live.feedIncident, en.live.detectionStale, en.live.checkedAgo, en.live.alertCountdown]) {
      expect(text).not.toContain("\u2014");
    }
  });
});

describe("open alerts", () => {
  const opened = new Date(2026, 11, 20, 12, 30).toISOString();
  const incident = { id: "i1", rule_key: "r1", subject_id: "z1", status: "open", opened_at: opened } as Incident;
  const empty = { ...zone("empty"), since: opened } as ZoneState;
  it("the Now card says the alert is open instead of counting down", () => {
    const html = renderToString(<NowCards zones={[empty]} rules={[RULE]} incidents={[incident]} />);
    expect(html).toContain("Alert open since 20 Dec, 12:30");
    expect(html).not.toContain("Alert is due");
    expect(html).not.toMatch(/Alert in \d+ s/);
  });
  it("on load an open incident becomes a feed line with its real time", () => {
    expect(incidentLines(new Set(), [incident], [RULE], [empty])).toEqual(["20 Dec, 12:30 Alert: Nobody on the office floor"]);
  });
});
