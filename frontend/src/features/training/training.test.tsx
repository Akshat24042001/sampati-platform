import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { PpeItem } from "@/features/ppe/queries";
import { ResultTable } from "./accuracy";
import { endAfter, isDone, keyAction, markedCount, nextUnmarked, percent, windowProblem } from "./logic";
import { MarkButtons } from "./marker";
import type { CheckResult, Sample } from "./queries";

const NOW = new Date("2026-12-22T10:00:00Z");
const sample = (id: string, labels: Sample["labels"] = {}): Sample => ({
  id, collection_id: "c1", taken_at: "2026-12-22T09:00:00Z", source: "camera", zone_key: null, labels,
});
const helmet: PpeItem = { id: "h", name: "Helmet", words: "helmet.", body_area: "head", enabled: true, preview: true };
const noop = (): void => undefined;

describe("marking keys", () => {
  it("maps 1, 2, 3, arrows and S", () => {
    expect(keyAction("1")).toEqual({ kind: "mark", value: "yes" });
    expect(keyAction("2")).toEqual({ kind: "mark", value: "no" });
    expect(keyAction("3")).toEqual({ kind: "mark", value: "unsure" });
    expect(keyAction("ArrowRight")).toEqual({ kind: "next" });
    expect(keyAction("ArrowLeft")).toEqual({ kind: "prev" });
    expect(keyAction("ArrowDown")).toEqual({ kind: "item", step: 1 });
    expect(keyAction("s")).toEqual({ kind: "skip" });
    expect(keyAction("x")).toBeNull();
  });
});

describe("marking progress", () => {
  const list = [sample("a", { h: "yes", v: "no" }), sample("b", { h: "yes" }), sample("c"), sample("d", { h: "no", v: "unsure" })];
  it("counts a picture once every item is marked", () => {
    expect(isDone(list[0], ["h", "v"])).toBe(true);
    expect(isDone(list[1], ["h", "v"])).toBe(false);
    expect(isDone(list[0], [])).toBe(false);
    expect(markedCount(list, ["h", "v"])).toBe(2);
  });
  it("skips to the next picture not fully marked, wrapping round", () => {
    expect(nextUnmarked(list, ["h", "v"], 0)).toBe(1);
    expect(nextUnmarked(list, ["h", "v"], 2)).toBe(1);
    expect(nextUnmarked([list[0]], ["h", "v"], 0)).toBe(0);
  });
  it("gives whole percents and needs an end in the future for a camera", () => {
    expect(percent(1, 3)).toBe(33);
    expect(percent(0, 0)).toBe(0);
    expect(windowProblem("", null, NOW)).toBeNull();
    expect(windowProblem("cam", null, NOW)).toBe("training.needEnd");
    expect(windowProblem("cam", new Date("2026-12-22T09:00:00Z"), NOW)).toBe("training.endInPast");
    expect(windowProblem("cam", endAfter(30, NOW), NOW)).toBeNull();
  });
});

describe("training screens", () => {
  it("shows Yes, No and Can't tell with the current mark pressed", () => {
    const html = renderToStaticMarkup(<MarkButtons sample={sample("a", { h: "no" })} item={helmet} focused onMark={noop} />);
    expect(html).toContain("Helmet");
    expect(html).toContain("Can&#x27;t tell");
    expect(html.match(/aria-pressed="true"/g)?.length).toBe(1);
  });
  it("shows right, missed and wrongly seen per item", () => {
    const score = { level: 0.3, right: 3, missed: 1, false_alarms: 1 };
    const result: CheckResult = {
      current_level: 0.3, pictures: 5, best_level: 0.2, best_right: 4, best_marked: 5,
      items: [{ item_id: "h", name: "Helmet", marked: 5, now: score, best: { ...score, level: 0.2, right: 4 } }],
    };
    const html = renderToStaticMarkup(<ResultTable result={result} />);
    expect(html).toContain("60%");
    expect(html).toContain("0.2 (80% right)");
    expect(html).not.toMatch(/precision|recall/i);
  });
});
