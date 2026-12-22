import { describe, expect, it } from "vitest";
import { explain } from "./format";
import type { Incident } from "./types";

const zones = [{ zone_key: "z1", name: "Window side" }] as never;
const make = (compare: string, threshold: number, value: number): Incident =>
  ({ id: "i", subject_id: "z1", measure: "people_in_zone", compare, threshold, value, condition_since: "2026-12-22T11:51:00Z" }) as unknown as Incident;

describe("people alert titles", () => {
  it("says what happened, not that a count is off", () => {
    expect(explain(make("gt", 0, 1), zones).title).toBe("Someone entered Window side");
    expect(explain(make("lt", 1, 0), zones).title).toBe("Nobody in Window side");
    expect(explain(make("gt", 3, 5), zones).title).toBe("Too many people in Window side");
    expect(explain(make("lt", 2, 1), zones).title).toBe("Too few people in Window side");
  });
  it("adds one plain line with what was seen and what is allowed", () => {
    expect(explain(make("gt", 0, 1), zones).detail).toBe("1 person seen inside. Nobody is allowed here.");
    expect(explain(make("gt", 0, 2), zones).detail).toBe("2 people seen inside. Nobody is allowed here.");
    expect(explain(make("lt", 1, 0), zones).detail).toBe("Nobody seen. At least 1 should be here.");
    expect(explain(make("gt", 3, 5), zones).detail).toBe("5 people seen. Allowed up to 3.");
    expect(explain(make("lt", 2, 1), zones).detail).toBe("1 person seen. Needs at least 2.");
  });
  it("says when only one person is in a zone that needs a pair", () => {
    expect(explain(make("eq", 1, 1), zones).title).toBe("Only one person in Window side");
    expect(explain(make("eq", 1, 1), zones).detail).toBe("1 person seen. Nobody should work here alone.");
    expect(explain(make("eq", 3, 3), zones).title).toBe("Exactly 3 people in Window side");
    expect(explain(make("eq", 3, 3), zones).detail).toBe("3 people seen.");
  });
});
