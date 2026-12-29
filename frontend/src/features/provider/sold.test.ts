import { describe, expect, it } from "vitest";
import { isHidden } from "@/components/app-shell";
import { blankUse, bodyOf, copyOf, formOf, libraryProblem } from "./library-logic";
import { KIT, kitFollowsTicks, monthlyTotal, soldBody, soldOf, ticksFollowKit, togglePack, type LibraryItem } from "./sold";

const item = (id: string, over: Partial<LibraryItem> = {}): LibraryItem => ({
  id, name: id, help: "", measure: "people_in_zone", compare: "gt", value: 0, value_open: false, for_seconds: 90,
  severity: "high", window: null, permit: "any", packs: ["Factory"], retired: false, price: 300, cameras_used: 0, ...over,
});
const LIB = [item("a"), item("b", { packs: ["Shop"], price: null }), item("kit", { measure: KIT, price: 800 })];

describe("what a client bought", () => {
  it("keeps no list apart from an empty list", () => {
    expect(soldOf(null)).toBeNull();
    expect(soldOf({})).toEqual({});
    expect(soldOf({ a: null, b: 2 })).toEqual({ a: "", b: "2" });
  });
  it("sends numbers, and nothing while one is wrong", () => {
    expect(soldBody({ a: "", b: "2" })).toEqual({ a: null, b: 2 });
    expect(soldBody({ a: "two" })).toBeUndefined();
  });
  it("a pack ticks its use cases, keeps typed numbers, and a second tap takes them off", () => {
    const on = togglePack({ a: "3" }, LIB, "Factory");
    expect(on).toEqual({ a: "3", kit: "" });
    expect(togglePack({ ...on, b: "" }, LIB, "Factory")).toEqual({ b: "" });
  });
  it("safety kit switch and kit use cases go together", () => {
    expect(kitFollowsTicks({ ppe: "off" }, {}, { kit: "" }, LIB)).toEqual({ ppe: "edit" });
    expect(kitFollowsTicks({ ppe: "edit" }, { kit: "" }, {}, LIB)).toEqual({ ppe: "off" });
    expect(kitFollowsTicks({ ppe: "edit" }, {}, { a: "" }, LIB)).toEqual({ ppe: "edit" });
    expect(ticksFollowKit({ a: "", kit: "" }, { ppe: "off" }, LIB)).toEqual({ a: "" });
  });
  it("adds up price times cameras and says what has no price", () => {
    expect(monthlyTotal({ a: "2", b: "", kit: "" }, LIB, 5)).toEqual({ rupees: 600 + 4000, unpriced: 1 });
  });
});

describe("library form", () => {
  it("saves back what it opened", () => {
    const saved = item("a", { for_seconds: 90, window: { days: [0], start: "22:00", end: "06:00" }, permit: "without" });
    expect(bodyOf(formOf(saved))).toMatchObject({ name: "a", measure: "people_in_zone", compare: "gt", value: 0, for_seconds: 90, window: saved.window, permit: "without", price: 300, packs: ["Factory"] });
  });
  it("says what is missing", () => {
    const form = { ...blankUse(), name: "New" };
    expect(libraryProblem(form)).toBeNull();
    for (const wrong of [{ name: " " }, { value: "x" }, { price: "-1" }, { value: "0", compare: "gt" as const, valueOpen: true }]) expect(libraryProblem({ ...form, ...wrong })).not.toBeNull();
  });
  it("a copy is a new use case", () => {
    expect(copyOf(item("a"))).toMatchObject({ id: null, name: "a (copy)" });
  });
});

it("hidden pages are matched by their own address only", () => {
  expect(isHidden("/rules/", ["rules"]) && isHidden("/rules", ["rules"])).toBe(true);
  expect(isHidden("/", ["rules"]) || isHidden("/zones/", ["rules"])).toBe(false);
});
