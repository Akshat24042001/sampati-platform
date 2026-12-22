import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { DayChart } from "./day-chart";
import { Heatmap } from "./heatmap";
import { ReportTiles } from "./report-tiles";
import { ReportsBody } from "./reports-screen";
import { StateChart, stateShares } from "./state-chart";
import type { Insights, Totals } from "./types";

const noop = (): void => undefined;
const FILTER = { from: "2026-12-01", to: "2026-12-07", zone: null, priority: "all" as const };
const HOURS = 24;

const totals = (over: Partial<Totals> = {}): Totals => ({
  alerts: 0, high: 0, medium: 0, low: 0, acknowledged_share: null, median_minutes_to_acknowledge: null, false_alarm_share: null,
  ...over,
});

const insights = (over: Partial<Insights> = {}): Insights => ({
  from_day: FILTER.from, to_day: FILTER.to, timezone: "Asia/Kolkata", totals: totals(), previous: totals(),
  per_day: [{ day: "2026-12-01", high: 0, medium: 0, low: 0 }], by_type: [], by_zone: [], busy_hours: [], state_time: [],
  camera_uptime: [], ...over,
});

const body = (status: "loading" | "error" | "ready", data?: Insights, error: string | null = null) =>
  renderToStaticMarkup(<ReportsBody status={status} data={data} error={error} filter={FILTER} onChange={noop} onRetry={noop} />);

describe("reports screen", () => {
  it("shows skeletons while loading", () => expect(body("loading")).toContain("Loading the report"));
  it("shows the server message and a retry", () => {
    const html = body("error", undefined, "Pick at most 92 days.");
    expect(html).toContain("Pick at most 92 days.");
    expect(html).toContain("Try again");
  });
  it("says when there were no alerts", () => expect(body("ready", insights())).toContain("No alerts in this period"));
  it("shows totals with the change in words", () => {
    const html = renderToStaticMarkup(
      <ReportTiles totals={totals({ alerts: 5, high: 2, acknowledged_share: 0.5, median_minutes_to_acknowledge: 4 })} previous={totals({ alerts: 3, high: 2 })} days={7} />,
    );
    expect(html).toContain("2 more than the 7 days before");
    expect(html).toContain("Same as the 7 days before");
    expect(html).toContain("50%");
    expect(html).toContain("4 min");
  });
});

describe("charts", () => {
  it("labels each day for screen readers and the keyboard", () => {
    const html = renderToStaticMarkup(<DayChart days={[{ day: "2026-12-03", high: 1, medium: 2, low: 0 }]} onPickDay={noop} />);
    expect(html).toContain("Thu 3 Dec: 1 high, 2 medium, 0 low");
    expect(html).toContain("High");
  });
  it("stripes hours the camera could not see and names them", () => {
    const hours: (number | null)[] = Array.from({ length: HOURS }, () => null);
    hours[14] = 3.24;
    const html = renderToStaticMarkup(<Heatmap zones={[{ zone_key: "z1", name: "Office floor", hours, known_share: 0.5 }]} />);
    expect(html).toContain("Office floor, 14:00 to 15:00: 3.2 people on average");
    expect(html).toContain("Office floor, 13:00 to 14:00: Can&#x27;t see");
    expect(html).toContain("repeating-linear-gradient");
  });
  it("shows each state share in words", () => {
    const zone = { zone_key: "z1", name: "Gate", states: [{ state: "covered" as const, seconds: 30 }, { state: "unknown" as const, seconds: 10 }] };
    expect(stateShares(zone).map((s) => s.share)).toEqual([0.75, 0.25]);
    const html = renderToStaticMarkup(<StateChart zones={[zone]} />);
    expect(html).toContain("Staffed 75%, Can&#x27;t see 25%");
  });
});
