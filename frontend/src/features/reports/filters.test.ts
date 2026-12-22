import { describe, expect, it } from "vitest";
import { addDays, apiQuery, dayCount, defaultFilter, matchPreset, parseFilter, presetRange, serialiseFilter } from "./filters";

// 22 December 2026, local time.
const TODAY = new Date(2026, 11, 22, 15, 0);

describe("date presets", () => {
  it("gives each range in local days", () => {
    expect(presetRange("today", TODAY)).toEqual({ from: "2026-12-22", to: "2026-12-22" });
    expect(presetRange("yesterday", TODAY)).toEqual({ from: "2026-12-21", to: "2026-12-21" });
    expect(presetRange("last7", TODAY)).toEqual({ from: "2026-12-16", to: "2026-12-22" });
    expect(presetRange("last30", TODAY)).toEqual({ from: "2026-11-23", to: "2026-12-22" });
    expect(presetRange("thisMonth", TODAY)).toEqual({ from: "2026-12-01", to: "2026-12-22" });
  });
  it("crosses month and year ends", () => {
    expect(addDays("2026-03-01", -1)).toBe("2026-02-28");
    expect(addDays("2026-12-31", 1)).toBe("2027-01-01");
    expect(dayCount("2026-12-16", "2026-12-22")).toBe(7);
  });
  it("finds the matching preset or custom", () => {
    expect(matchPreset("2026-12-16", "2026-12-22", TODAY)).toBe("last7");
    expect(matchPreset("2026-12-02", "2026-12-05", TODAY)).toBe("custom");
  });
});

describe("filter in the URL", () => {
  it("defaults to the last 7 days, all zones, all priorities", () => {
    expect(parseFilter("", TODAY)).toEqual(defaultFilter(TODAY));
    expect(defaultFilter(TODAY)).toEqual({ from: "2026-12-16", to: "2026-12-22", zone: null, priority: "all" });
  });
  it("reads back what it writes", () => {
    const f = { from: "2026-12-01", to: "2026-12-05", zone: "z1", priority: "high" as const };
    expect(serialiseFilter(f)).toBe("?from=2026-12-01&to=2026-12-05&zone=z1&p=high");
    expect(parseFilter(serialiseFilter(f), TODAY)).toEqual(f);
  });
  it("leaves out defaults when writing", () => {
    expect(serialiseFilter(defaultFilter(TODAY))).toBe("?from=2026-12-16&to=2026-12-22");
  });
  it("falls back on bad dates, a reversed range or an unknown priority", () => {
    const base = defaultFilter(TODAY);
    expect(parseFilter("?from=2026-02-30&to=2026-03-01", TODAY).from).toBe(base.from);
    expect(parseFilter("?from=2026-12-05&to=2026-12-01", TODAY).to).toBe(base.to);
    expect(parseFilter("?p=urgent", TODAY).priority).toBe("all");
  });
  it("names the API fields", () => {
    const f = { from: "2026-12-01", to: "2026-12-05", zone: "z1", priority: "low" as const };
    expect(apiQuery(f)).toBe("from=2026-12-01&to=2026-12-05&zone_key=z1&severity=low");
    expect(apiQuery({ ...f, zone: null, priority: "all" })).toBe("from=2026-12-01&to=2026-12-05");
  });
});
