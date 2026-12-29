import { describe, expect, it } from "vitest";
import { limitOf, planOf } from "./logic";
import { FEATURE } from "./texts";

const plans = { basic: { reports: "view", zones: "view" }, full: { reports: "view", zones: "edit" } };

describe("Aivaura page", () => {
  it("names the plan, and says own choice when a part differs", () => {
    expect(planOf({ reports: "view", zones: "edit" }, plans)).toBe("full");
    expect(planOf({ reports: "off", zones: "edit" }, plans)).toBe("custom");
  });
  it("reads limits", () => {
    expect([limitOf(""), limitOf("8")]).toEqual([null, 8]);
    for (const wrong of ["0", "-1", "2.5", "many", "1001"]) expect(limitOf(wrong)).toBeUndefined();
  });
  it("has words for every feature", () => {
    for (const words of Object.values(FEATURE)) expect(words.name && words.help).toBeTruthy();
  });
});
