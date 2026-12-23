import { describe, expect, it } from "vitest";
import { clockOn, explain, howLong, segments, stateLabel, zoneStateLabel } from "./format";
import type { Incident, ZoneState } from "./types";

describe("restricted zone words", () => {
  it("reads Clear when nobody is inside and Someone inside otherwise", () => {
    expect(zoneStateLabel({ state: "covered", min_people: 0, max_people: 0 })).toBe("Clear");
    expect(zoneStateLabel({ state: "over_limit", min_people: 0, max_people: 0 })).toBe("Someone inside");
  });
  it("keeps the usual words for zones whose rules set limits", () => {
    expect(zoneStateLabel({ state: "covered", min_people: 1, max_people: 3 })).toBe("Staffed");
    expect(zoneStateLabel({ state: "over_limit", min_people: 0, max_people: 5 })).toBe("Too many");
    expect(stateLabel("unknown", true)).toBe("Can't see");
  });
  it("shows only the count for a zone with no rule limits, never Staffed or Short", () => {
    expect(zoneStateLabel({ state: "covered", min_people: 0, max_people: null, count: 3 })).toBe("3 people");
    expect(zoneStateLabel({ state: "covered", min_people: 0, max_people: null, count: 1 })).toBe("1 person");
    expect(zoneStateLabel({ state: "empty", min_people: 0, max_people: null })).toBe("Watching");
    expect(zoneStateLabel({ state: "unknown", min_people: 0, max_people: null, count: null })).toBe("Can't see");
    expect(zoneStateLabel({ state: "off", min_people: 0, max_people: null })).toBe("Off");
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
    expect(explain({ ...incident, value: 2 }, zones).detail).toBe("2 people not moving.");
  });
});

describe("safety kit alert title", () => {
  it("says safety kit missing", () => {
    const incident = { subject_id: "z1", measure: "people_missing_ppe", compare: "gt", threshold: 0, value: 1 } as unknown as Incident;
    const zones = [{ zone_key: "z1", name: "Line 2" }] as unknown as ZoneState[];
    expect(explain(incident, zones).title).toBe("Safety kit missing in Line 2");
    expect(explain(incident, zones).detail).toBe("1 person without the kit.");
  });
});

describe("exact times on the zone bar", () => {
  it("says how long in plain words", () => {
    expect(howLong(45_000)).toBe("45 s");
    expect(howLong(435_000)).toBe("7 min 15 s");
    expect(howLong(7_500_000)).toBe("2 h 5 min");
  });
  it("gives every piece its start and end", () => {
    const parts = segments(
      [{ state: "covered", started_at: "2026-12-23T04:00:00Z", ended_at: "2026-12-23T05:00:00Z" }],
      "2026-12-23T03:00:00Z",
      "2026-12-23T06:00:00Z",
    );
    expect(parts.map((p) => [p.state, p.from, p.to])).toEqual([
      ["unknown", "2026-12-23T03:00:00.000Z", "2026-12-23T04:00:00.000Z"],
      ["covered", "2026-12-23T04:00:00.000Z", "2026-12-23T05:00:00.000Z"],
      ["unknown", "2026-12-23T05:00:00.000Z", "2026-12-23T06:00:00.000Z"],
    ]);
  });
});
