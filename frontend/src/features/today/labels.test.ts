import { describe, expect, it } from "vitest";
import { clockOn, explain, stateLabel, zoneStateLabel } from "./format";
import type { Incident, ZoneState } from "./types";

describe("restricted zone words", () => {
  it("reads Clear when nobody is inside and Someone inside otherwise", () => {
    expect(zoneStateLabel({ state: "covered", max_people: 0 })).toBe("Clear");
    expect(zoneStateLabel({ state: "over_limit", max_people: 0 })).toBe("Someone inside");
  });
  it("keeps the usual words for other zones", () => {
    expect(zoneStateLabel({ state: "covered", max_people: 3 })).toBe("Staffed");
    expect(zoneStateLabel({ state: "over_limit", max_people: null })).toBe("Too many");
    expect(stateLabel("unknown", true)).toBe("Can't see");
  });
});

describe("clockOn", () => {
  const now = new Date(2026, 11, 22, 15, 0);
  it("shows only the time for today", () => expect(clockOn(new Date(2026, 11, 22, 13, 35).toISOString(), now)).toBe("13:35"));
  it("adds the date for another day", () => expect(clockOn(new Date(2026, 11, 20, 13, 35).toISOString(), now)).toBe("20 Dec, 13:35"));
});

describe("alert titles", () => {
  it("names a no-movement alert in plain words", () => {
    const incident = { subject_id: "z1", measure: "people_still_in_zone", compare: "gt", threshold: 0, value: 1 } as unknown as Incident;
    const zones = [{ zone_key: "z1", name: "Packing line" }] as unknown as ZoneState[];
    expect(explain(incident, zones).title).toBe("Someone has not moved in Packing line");
  });
});

describe("safety kit alert title", () => {
  it("says safety kit missing", () => {
    const incident = { subject_id: "z1", measure: "people_missing_ppe", compare: "gt", threshold: 0, value: 1 } as unknown as Incident;
    const zones = [{ zone_key: "z1", name: "Line 2" }] as unknown as ZoneState[];
    expect(explain(incident, zones).title).toBe("Safety kit missing in Line 2");
  });
});
