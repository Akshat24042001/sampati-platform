import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { cameraHealth } from "@/features/cameras/health";
import { HealthDot } from "@/features/cameras/camera-list";
import type { Camera } from "@/features/cameras/types";
import { OffTile } from "@/features/live/live-screen";
import { SetupCard, setupSteps } from "./setup-card";
import type { ZoneState } from "./types";

const cam = (over: Partial<Camera> = {}): Camera => ({ id: "c1", name: "Gate", source_kind: "rtsp", enabled: true, ...over }) as Camera;
const zone = (state: ZoneState["state"], camera = "c1"): ZoneState => ({ zone_key: "z", name: "Z", camera_id: camera, state }) as ZoneState;

describe("camera health", () => {
  it("is Off when switched off, whatever the zones say", () => expect(cameraHealth(cam({ enabled: false }), [zone("covered")])).toBe("off"));
  it("is Healthy when a zone is being read", () => expect(cameraHealth(cam(), [zone("empty")])).toBe("healthy"));
  it("is Can't see when every zone is unknown, never Healthy", () => expect(cameraHealth(cam(), [zone("unknown")])).toBe("cantSee"));
  it("has no claim for a camera without a zone", () => expect(cameraHealth(cam(), [zone("covered", "other")])).toBe("none"));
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
