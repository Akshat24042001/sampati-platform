import { describe, expect, it } from "vitest";
import { clampPage, filterRows, pageCount, pageRange, pageSlice, sortRows } from "./data-table-helpers";

const rows = [{ n: "Pantry", v: 3 }, { n: "gate", v: 10 }, { n: "Dock", v: 2 }];

describe("filterRows", () => {
  it("keeps everything for an empty search", () => {
    expect(filterRows(rows, "  ", (r, q) => r.n.toLowerCase().includes(q))).toHaveLength(3);
  });
  it("matches without caring about case", () => {
    expect(filterRows(rows, "GA", (r, q) => r.n.toLowerCase().includes(q)).map((r) => r.n)).toEqual(["gate"]);
  });
  it("keeps everything when there is no filter function", () => {
    expect(filterRows(rows, "x")).toHaveLength(3);
  });
});

describe("sortRows", () => {
  it("sorts numbers as numbers, both ways, without changing the input", () => {
    expect(sortRows(rows, (r) => r.v, "asc").map((r) => r.v)).toEqual([2, 3, 10]);
    expect(sortRows(rows, (r) => r.v, "desc").map((r) => r.v)).toEqual([10, 3, 2]);
    expect(rows[0].n).toBe("Pantry");
  });
  it("sorts text without caring about case", () => {
    expect(sortRows(rows, (r) => r.n, "asc").map((r) => r.n)).toEqual(["Dock", "gate", "Pantry"]);
  });
  it("keeps the order for equal values", () => {
    const same = [{ k: 1, id: "a" }, { k: 1, id: "b" }, { k: 0, id: "c" }];
    expect(sortRows(same, (r) => r.k, "desc").map((r) => r.id)).toEqual(["a", "b", "c"]);
  });
  it("leaves the order alone with no sort value", () => {
    expect(sortRows(rows, undefined, "asc")).toEqual(rows);
  });
});

describe("paging", () => {
  const items = Array.from({ length: 23 }, (_, i) => i + 1);
  it("counts pages, at least one", () => {
    expect(pageCount(0, 10)).toBe(1);
    expect(pageCount(23, 10)).toBe(3);
  });
  it("slices and clamps the page", () => {
    expect(pageSlice(items, 3, 10)).toEqual([21, 22, 23]);
    expect(pageSlice(items, 99, 10)).toEqual([21, 22, 23]);
    expect(pageSlice(items, 0, 10)[0]).toBe(1);
    expect(clampPage(5, 23, 10)).toBe(3);
  });
  it("gives the range text numbers", () => {
    expect(pageRange(1, 23, 10)).toEqual({ from: 1, to: 10 });
    expect(pageRange(3, 23, 10)).toEqual({ from: 21, to: 23 });
    expect(pageRange(1, 0, 10)).toEqual({ from: 0, to: 0 });
  });
});
