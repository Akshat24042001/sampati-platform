import { describe, expect, it } from "vitest";
import { rulesHref, zoneParams, zonesHref } from "./links";

const read = (href: string) => zoneParams(new URLSearchParams(href.split("?")[1]));

describe("links between cameras, zones and rules", () => {
  it("reads back what the links carry", () => {
    expect(read(zonesHref("c1", true))).toEqual({ camera: "c1", zone: null, add: true });
    expect(read(zonesHref("c1"))).toEqual({ camera: "c1", zone: null, add: false });
    expect(read(rulesHref("z1", true))).toEqual({ camera: null, zone: "z1", add: true });
    expect(read(rulesHref("z1"))).toEqual({ camera: null, zone: "z1", add: false });
  });

  it("is empty for a plain address", () => {
    expect(zoneParams(new URLSearchParams())).toEqual({ camera: null, zone: null, add: false });
  });
});
