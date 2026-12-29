import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { cameraHealth, healthDetail, type CameraStatus } from "@/features/cameras/health";
import { NetworkNotice } from "@/features/cameras/network-notice";
import { HealthDot } from "@/features/cameras/camera-list";
import type { Camera } from "@/features/cameras/types";
import { OffTile } from "@/features/live/live-screen";
import { SetupCard, setupSteps } from "./setup-card";
import type { ZoneState } from "./types";

const cam = (over: Partial<Camera> = {}): Camera => ({ id: "c1", name: "Gate", source_kind: "rtsp", enabled: true, ...over }) as Camera;
const zone = (state: ZoneState["state"], camera = "c1"): ZoneState => ({ zone_key: "z", name: "Z", camera_id: camera, state }) as ZoneState;

const live = (status: CameraStatus["status"], over: Partial<CameraStatus> = {}): CameraStatus => ({ camera_id: "c1", name: "Gate", status, drops: 0, reason: null, since: null, ...over });

describe("camera health", () => {
  it("is Off when switched off, whatever the zones say", () => expect(cameraHealth(cam({ enabled: false }), live("healthy"), [zone("covered")])).toBe("off"));
  it("is what the server judged, even while its zones are unknown for a moment", () => {
    expect(cameraHealth(cam(), live("weak"), [zone("unknown")])).toBe("weak");
    expect(cameraHealth(cam(), live("reconnecting"), [zone("unknown")])).toBe("reconnecting");
    expect(cameraHealth(cam(), live("cannot_see"), [zone("unknown")])).toBe("cantSee");
  });
  it("has no claim without an answer, or for a camera never watched that has no zone", () => {
    expect(cameraHealth(cam(), undefined, [zone("covered")])).toBe("none");
    expect(cameraHealth(cam(), live("starting"), [zone("covered", "other")])).toBe("none");
  });
  it("says what is wrong in one line", () => {
    expect(healthDetail(live("weak", { drops: 7 }), 30)).toBe("Lost the picture 7 times in 30 minutes");
    expect(healthDetail(live("cannot_see", { reason: "dark", since: new Date().toISOString() }), 30)).toContain("Too dark to see since");
    expect(healthDetail(live("healthy"), 30)).toBeNull();
  });
  it("names a network problem once for the whole site", () => {
    expect(renderToStaticMarkup(<NetworkNotice show />)).toContain("Network problem at this site");
    expect(renderToStaticMarkup(<NetworkNotice show={false} />)).toBe("");
  });
  it("shows a dot with a word", () => {
    expect(renderToStaticMarkup(<HealthDot health="cantSee" />)).toContain("Can&#x27;t see");
    expect(renderToStaticMarkup(<HealthDot health="none" />)).toBe("");
  });
});

describe("setup checklist", () => {
  it("lists what is missing, with links", () => {
    const html = renderToStaticMarkup(<SetupCard steps={setupSteps([cam({ enabled: false })], [], 0)} />);
    expect(html).toContain("Cameras on");
    expect(html).toContain('href="/cameras"');
    expect(html).toContain("A rule exists");
  });
  it("flags a camera with no zone", () => {
    const steps = setupSteps([cam()], [], 1);
    expect(steps.map((s) => s.done)).toEqual([true, false, true]);
  });
  it("is hidden when everything is done", () => {
    expect(renderToStaticMarkup(<SetupCard steps={setupSteps([cam()], [zone("covered")], 2)} />)).toBe("");
  });
});

describe("off camera tile", () => {
  it("is grey, says Off and links to Cameras", () => {
    const html = renderToStaticMarkup(<OffTile name="Gate" />);
    expect(html).toContain("Off");
    expect(html).toContain('href="/cameras"');
  });
});
