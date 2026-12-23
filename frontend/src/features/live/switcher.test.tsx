import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { Incident, ZoneState } from "@/features/today/types";
import { newAlerts } from "@/features/alerts/alert-toasts";
import { cameraTone } from "./camera-strip";
import { chipColour, DetectionTileView } from "./detection-tile";
import { AlertsCard } from "./activity-feed";

/** A zone whose rule needs at least one person, unless other limits are given. */
function zone(camera: string, state: ZoneState["state"], max: number | null = null, min = max === null ? 1 : 0): ZoneState {
  return { zone_key: `${camera}-${state}`, name: "Window side", camera_id: camera, state, max_people: max, min_people: min, count: 0, since: null, periods: [], polygon: [] } as unknown as ZoneState;
}

function incident(id: string, status = "open", severity = "high"): Incident {
  return { id, status, severity, subject_id: "z", measure: "people_in_zone", compare: "gt", threshold: 0, value: 1, opened_at: "2026-12-22T10:00:00Z", condition_since: "2026-12-22T10:00:00Z" } as unknown as Incident;
}

describe("camera switcher dot", () => {
  it("shows the worst zone on the camera", () => {
    expect(cameraTone("a", [zone("a", "covered"), zone("a", "empty")])).toBe("bad");
    expect(cameraTone("a", [zone("a", "covered"), zone("a", "short")])).toBe("short");
    expect(cameraTone("a", [zone("a", "covered")])).toBe("ok");
    expect(cameraTone("a", [zone("b", "empty")])).toBe("none");
  });
  it("treats a restricted zone with nobody inside as fine and someone inside as bad", () => {
    expect(cameraTone("a", [zone("a", "covered", 0)])).toBe("ok");
    expect(cameraTone("a", [zone("a", "over_limit", 0)])).toBe("bad");
  });
  it("never shows Can't see as fine", () => {
    expect(cameraTone("a", [zone("a", "unknown")])).toBe("unknown");
    expect(cameraTone("a", [zone("a", "unknown", null, 0)])).toBe("unknown");
  });
  it("never shows a zone with no rule limits as a problem by its count", () => {
    expect(cameraTone("a", [zone("a", "empty", null, 0)])).toBe("ok");
  });
});

describe("zone chips on a tile", () => {
  it("writes each zone state in words with its colour", () => {
    const html = renderToStaticMarkup(<DetectionTileView name="Meeting room" state="showing" src="/x" age={1} zones={[zone("a", "over_limit", 0)]} />);
    expect(html).toContain("Window side: Someone inside");
    expect(chipColour(zone("a", "covered", 0))).toBe("bg-ok");
  });
  it("hides the chips when the camera cannot be seen", () => {
    const html = renderToStaticMarkup(<DetectionTileView name="Meeting room" state="cantSee" src={null} age={null} zones={[zone("a", "covered")]} />);
    expect(html).not.toContain("Window side");
  });
});

describe("new alert pop-ups", () => {
  it("does not pop up alerts that were already open at the first load", () => {
    expect(newAlerts(null, [incident("1")])).toEqual([]);
  });
  it("pops up only open alerts not seen before", () => {
    const seen = new Set(["1"]);
    expect(newAlerts(seen, [incident("1"), incident("2"), incident("3", "acknowledged")]).map((i) => i.id)).toEqual(["2"]);
  });
});

describe("live alerts card", () => {
  it("says All clear when nothing is open and counts open alerts", () => {
    expect(renderToStaticMarkup(<AlertsCard incidents={[]} zones={[]} />)).toContain("All clear");
    expect(renderToStaticMarkup(<AlertsCard incidents={[incident("1"), incident("2")]} zones={[]} />)).toContain("2 open");
  });
});
