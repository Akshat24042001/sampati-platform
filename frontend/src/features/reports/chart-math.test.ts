import { describe, expect, it } from "vitest";
import { change, heatLevel, hourSpan, niceMax, oneDecimal, partPercent, percent, ticks } from "./chart-math";

describe("axis", () => {
  it("rounds the top up to 1, 2 or 5 times ten", () => {
    expect(niceMax(0)).toBe(1);
    expect(niceMax(1)).toBe(1);
    expect(niceMax(3)).toBe(5);
    expect(niceMax(7)).toBe(10);
    expect(niceMax(12)).toBe(20);
    expect(niceMax(51)).toBe(100);
  });
  it("gives whole ticks from zero to the top", () => {
    expect(ticks(0)).toEqual([0, 1]);
    expect(ticks(7)).toEqual([0, 2, 4, 6, 8]);
    expect(ticks(3)).toEqual([0, 1, 2, 3]);
    expect(ticks(20)).toEqual([0, 5, 10, 15, 20]);
  });
});

describe("heat steps", () => {
  it("is null when the camera could not see, never the lightest step", () => {
    expect(heatLevel(null, 4)).toBeNull();
  });
  it("puts zero in step 1 and the largest in step 5", () => {
    expect(heatLevel(0, 4)).toBe(1);
    expect(heatLevel(4, 4)).toBe(5);
    expect(heatLevel(2, 4)).toBe(3);
    expect(heatLevel(0, 0)).toBe(1);
  });
});

describe("numbers", () => {
  it("shows shares and changes", () => {
    expect(percent(0.456)).toBe(46);
    expect(percent(null)).toBeNull();
    expect(partPercent(1, 4)).toBe(25);
    expect(partPercent(1, 0)).toBe(0);
    expect(change(5, 3)).toEqual({ direction: "up", by: 2 });
    expect(change(1, 3)).toEqual({ direction: "down", by: 2 });
    expect(change(2, 2)).toEqual({ direction: "same", by: 0 });
  });
  it("writes hours and decimals", () => {
    expect(hourSpan(14)).toEqual({ from: "14:00", to: "15:00" });
    expect(oneDecimal(3.24)).toBe("3.2");
    expect(oneDecimal(3)).toBe("3");
  });
});
