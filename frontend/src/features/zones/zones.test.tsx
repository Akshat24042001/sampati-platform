import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  addCorner, canSave, closesShape, draftOf, finishShape, labelSpot, listOrder, moveCorner, newDraft, overlapShare, removeCorner,
  rulesUsingZone, summary, toFraction, zoneBody, zoneChanged, zoneTone, type Draft, type Zone,
} from "./editor";
import { alertRule, suggestName, typicalHint } from "./purposes";
import { COUNTING_FALLBACK, deleteZone, fetchCounting, fetchTypical, saveCounting, saveZone, saveZoneWithAlert } from "./queries";
import { ZoneCanvas } from "./zone-canvas";
import { PurposePicker, ZoneForm } from "./zone-form";
import { ZoneList } from "./zone-list";

const HTTP_OK = 200;
const HTTP_REFUSED = 422;
const noop = (): void => undefined;
const SQUARE = [{ x: 0.1, y: 0.1 }, { x: 0.9, y: 0.1 }, { x: 0.9, y: 0.9 }];

const reply = (data: unknown, status = HTTP_OK): Response =>
  new Response(JSON.stringify(status === HTTP_OK ? { data, error: null } : { data: null, error: data }), { status });

const zone: Zone = { id: "z1", name: "Packing", polygon: SQUARE, min_people: 1, max_people: null, purpose: "staffed" };

describe("drawing", () => {
  it("turns a click into a fraction of the picture, kept inside 0 to 1", () => {
    const rect = { left: 100, top: 50, width: 200, height: 100 };
    expect(toFraction(rect, 200, 100)).toEqual({ x: 0.5, y: 0.5 });
    expect(toFraction(rect, 0, 900)).toEqual({ x: 0, y: 1 });
  });
  it("adds corners one by one", () => {
    const points = addCorner(addCorner([], { x: 0.1, y: 0.2 }), { x: 0.3, y: 0.4 });
    expect(points).toEqual([{ x: 0.1, y: 0.2 }, { x: 0.3, y: 0.4 }]);
  });
  it("moves one corner and leaves the others", () => {
    const moved = moveCorner(SQUARE, 1, { x: 0.8, y: 0.3 });
    expect(moved[1]).toEqual({ x: 0.8, y: 0.3 });
    expect(moved[0]).toEqual(SQUARE[0]);
    expect(SQUARE[1]).toEqual({ x: 0.9, y: 0.1 });
  });
  it("deletes a corner", () => {
    expect(removeCorner(SQUARE, 0)).toEqual(SQUARE.slice(1));
  });
  it("shows a handle for each corner and the feet count in words", () => {
    const html = renderToStaticMarkup(
      <ZoneCanvas pictureUrl="blob:x" zones={[]} selectedId={null} polygon={SQUARE} tone="normal" drawing={false} feet={[{ x: 0.5, y: 0.5 }]} onChange={noop} />,
    );
    expect(html.match(/aria-label="Corner \d/g)).toHaveLength(SQUARE.length);
    expect(html).toContain("<circle");
  });
});

describe("save a zone", () => {
  const fetchMock = vi.fn<typeof fetch>();
  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
  });

  const draft = (over: Partial<Draft> = {}): Draft => ({ ...newDraft(), name: " Bay ", polygon: SQUARE, ...over });

  it("needs a name and three corners", () => {
    expect(canSave(draft())).toBe(true);
    expect(canSave(draft({ name: " " }))).toBe(false);
    expect(canSave(draft({ polygon: SQUARE.slice(0, 2) }))).toBe(false);
  });
  it("needs a number for a capacity limit, but not for a staffed post", () => {
    expect(canSave(draft({ purpose: "capacity" }))).toBe(false);
    expect(canSave(draft({ purpose: "capacity", people: "8" }))).toBe(true);
    expect(canSave(draft({ purpose: "capacity", people: "0" }))).toBe(false);
    expect(canSave(draft({ purpose: "staffed" }))).toBe(true);
    expect(canSave(draft({ purpose: "staffed", people: "two" }))).toBe(false);
  });
  it("sends a new zone with POST and its purpose, never people needed or allowed", async () => {
    fetchMock.mockResolvedValueOnce(reply(zone));
    await saveZone("c1", draft());
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/v1/zones");
    expect(init?.method).toBe("POST");
    expect(JSON.parse(String(init?.body))).toEqual({ camera_id: "c1", name: "Bay", polygon: SQUARE, purpose: "watch", people: null });
  });
  it("sends an existing zone with PATCH and the number only for purposes that use it", async () => {
    fetchMock.mockResolvedValueOnce(reply(zone));
    await saveZone("c1", { ...draftOf(zone), people: "3" });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/v1/zones/z1");
    expect(init?.method).toBe("PATCH");
    expect(JSON.parse(String(init?.body)).people).toBe(3);
    expect(zoneBody({ ...draft(), purpose: "restricted", people: "3" }).people).toBeNull();
  });
  it("adds the starting alert to the same draft when asked", async () => {
    const made: Zone = { ...zone, id: "z9", name: "Store", purpose: "restricted", min_people: 0, max_people: 0 };
    fetchMock.mockResolvedValueOnce(reply(made)).mockResolvedValueOnce(reply({}));
    await saveZoneWithAlert("c1", draft({ purpose: "restricted" }), true);
    expect(fetchMock.mock.calls.map((c) => c[0])).toEqual(["/api/v1/zones", "/api/v1/rules"]);
    const rule = JSON.parse(String(fetchMock.mock.calls[1][1]?.body));
    expect(rule).toMatchObject({ measure: "people_in_zone", zone_ids: ["z9"], compare: "gt", value: 0, for_seconds: 5, severity: "high" });
    fetchMock.mockReset();
    fetchMock.mockResolvedValueOnce(reply({ ...made, purpose: "watch" }));
    await saveZoneWithAlert("c1", draft(), true);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
  it("passes on the plain reason when the shape is refused", async () => {
    fetchMock.mockResolvedValueOnce(reply("The lines of this shape cross each other.", HTTP_REFUSED));
    await expect(saveZone("c1", draft())).rejects.toThrow("cross each other");
  });
  it("deletes a zone", async () => {
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({ data: null, error: null }), { status: HTTP_OK }));
    await deleteZone("z1");
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/zones/z1");
    expect(fetchMock.mock.calls[0][1]?.method).toBe("DELETE");
  });
});

describe("zone editor on the picture", () => {
  const OTHER: Zone = { id: "z2", name: "Store", polygon: [{ x: 0.5, y: 0.6 }, { x: 0.7, y: 0.4 }, { x: 0.6, y: 0.9 }], min_people: 0, max_people: 0, purpose: "restricted" };
  it("puts the name chip at the top-left of the shape", () => {
    expect(labelSpot(OTHER.polygon)).toEqual({ x: 0.5, y: 0.4 });
    expect(labelSpot([])).toEqual({ x: 0, y: 0 });
  });
  it("colours by purpose, with Ignore areas grey", () => {
    expect(zoneTone(OTHER)).toBe("restricted");
    expect(zoneTone(zone)).toBe("staffed");
    expect(zoneTone({ purpose: "watch" })).toBe("normal");
    expect(zoneTone({ purpose: "keep_clear" })).toBe("restricted");
    expect(zoneTone({ purpose: "ignore" })).toBe("ignore");
  });
  it("draws Ignore areas hatched and lists them last", () => {
    const road: Zone = { ...OTHER, id: "z3", name: "Road", purpose: "ignore", max_people: null };
    const html = renderToStaticMarkup(<ZoneCanvas pictureUrl={null} zones={[road]} selectedId={null} polygon={[]} tone="normal" drawing={false} feet={[]} onChange={noop} />);
    expect(html).toContain("url(#zone-ignore-hatch)");
    expect(listOrder([road, OTHER]).map((z) => z.name)).toEqual(["Store", "Road"]);
    const list = renderToStaticMarkup(<ZoneList zones={[road]} selectedId={null} canManage busy={false} onSelect={noop} onDelete={noop} onAddAlert={noop} />);
    expect(list).toContain("Never counted");
    expect(list).not.toContain("Add alert");
  });
  it("shows the drawing toolbar on the picture", () => {
    const html = renderToStaticMarkup(<ZoneCanvas pictureUrl={null} zones={[]} selectedId={null} polygon={SQUARE} tone="normal" drawing feet={[]} onChange={noop} />);
    expect(html).toContain("Click corner 4 · 3 of at least 3");
    expect(html).toContain("Remove last corner");
    expect(html).toContain("Finish shape");
  });
  it("closes the shape on the first corner only once it has three corners", () => {
    expect(closesShape(SQUARE, { x: 0.11, y: 0.1 })).toBe(true);
    expect(closesShape(SQUARE.slice(0, 2), { x: 0.1, y: 0.1 })).toBe(false);
    expect(closesShape(SQUARE, { x: 0.5, y: 0.5 })).toBe(false);
  });
  it("drops the extra corners a double-click adds", () => {
    expect(finishShape([...SQUARE, { x: 0.9, y: 0.9 }, { x: 0.9005, y: 0.9 }])).toEqual(SQUARE);
  });
  it("says the people rule in a few words", () => {
    expect(summary(OTHER)).toEqual({ key: "none", vars: {} });
    expect(summary(zone)).toEqual({ key: "atLeast", vars: { n: 1 } });
    expect(summary({ min_people: 0, max_people: 4 })).toEqual({ key: "atMost", vars: { n: 4 } });
    expect(summary({ min_people: 2, max_people: 4 })).toEqual({ key: "range", vars: { min: 2, max: 4 } });
    expect(summary({ min_people: 0, max_people: null })).toEqual({ key: "free", vars: {} });
  });
  it("finds the rules that use a zone", () => {
    const rules = [{ name: "A", zone_ids: ["z1"] }, { name: "B", zone_ids: ["z2"] }];
    expect(rulesUsingZone(rules, "z2").map((r) => r.name)).toEqual(["B"]);
    expect(rulesUsingZone(rules, "z9")).toEqual([]);
  });
  it("knows when only the counting mode changed", () => {
    expect(zoneChanged({ ...draftOf(zone), countBy: "body" }, zone)).toBe(false);
    expect(zoneChanged({ ...draftOf(zone), name: "Bay" }, zone)).toBe(true);
    expect(zoneChanged({ ...draftOf(zone), purpose: "capacity" }, zone)).toBe(true);
    expect(zoneChanged({ ...draftOf(zone), people: "2" }, zone)).toBe(true);
    expect(zoneChanged(newDraft(), undefined)).toBe(true);
  });
  it("turns the percent typed into a share in range", () => {
    expect(overlapShare("30", 0.05, 1)).toBe(0.3);
    expect(overlapShare("2", 0.05, 1)).toBeNull();
    expect(overlapShare("", 0.05, 1)).toBeNull();
  });
  it("draws every saved zone with its name and dims them while one is open", () => {
    const html = renderToStaticMarkup(
      <ZoneCanvas pictureUrl={null} zones={[zone, OTHER]} selectedId="z1" polygon={SQUARE} tone="staffed" drawing={false} feet={[]} onChange={noop} />,
    );
    expect(html).toContain("Store");
    expect(html).toContain("fill-bad/20");
    expect(html).toContain("opacity-40");
    expect(html.match(/<polygon/g)).toHaveLength(2);
  });
  it("lists zones with purpose, people rule and rules using them, or says there are none", () => {
    const html = renderToStaticMarkup(<ZoneList zones={[OTHER]} ruleCounts={new Map([["z2", 2]])} selectedId={null} canManage busy={false} onSelect={noop} onDelete={noop} />);
    for (const text of ["Store", "Restricted", "Nobody allowed", "Used by 2 rules", "Delete Store"]) expect(html).toContain(text);
    const bare = renderToStaticMarkup(<ZoneList zones={[OTHER]} selectedId={null} canManage busy={false} onSelect={noop} onDelete={noop} onAddAlert={noop} />);
    expect(bare).toContain("Add alert");
    expect(renderToStaticMarkup(<ZoneList zones={[]} selectedId={null} canManage busy={false} onSelect={noop} onDelete={noop} />)).toContain("No zones on this camera yet");
  });
});

describe("how a person counts as inside", () => {
  const fetchMock = vi.fn<typeof fetch>();
  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
  });
  const now = { countBy: "feet" as const, overlap: 0.3, min: 0.05, max: 1 };
  it("saves only what changed, at zone level", async () => {
    fetchMock.mockImplementation(async () => reply({}));
    await saveCounting("z1", { ...draftOf(zone), countBy: "body", overlap: "50" }, now);
    expect(fetchMock.mock.calls.map((c) => c[0])).toEqual(["/api/v1/settings/zone.count_by", "/api/v1/settings/zone.body_overlap"]);
    expect(JSON.parse(String(fetchMock.mock.calls[0][1]?.body))).toEqual({ level: "zone", target_id: "z1", value: "body" });
    expect(JSON.parse(String(fetchMock.mock.calls[1][1]?.body))).toEqual({ level: "zone", target_id: "z1", value: 0.5 });
  });
  it("sends nothing when nothing was touched", async () => {
    await saveCounting("z1", draftOf(zone), now);
    expect(fetchMock).not.toHaveBeenCalled();
  });
  it("falls back to feet when the setting is not known yet", async () => {
    fetchMock.mockImplementation(async () => reply("Unknown setting.", 404));
    expect(await fetchCounting("z1")).toEqual(COUNTING_FALLBACK);
  });
  it("shows the counting choice and the share box only for the body", () => {
    const html = renderToStaticMarkup(
      <ZoneForm draft={{ ...draftOf(zone), countBy: "body" }} counting={now} saving={false} blocked={false} error={null} alert={null} onAlert={noop}
        onChange={noop} onSave={noop} onDelete={noop} onCancel={noop} />,
    );
    for (const text of ["How a person counts as inside", "Feet inside", "Any part of the body", "How much of the person must be inside"]) expect(html).toContain(text);
    const feet = renderToStaticMarkup(
      <ZoneForm draft={draftOf(zone)} counting={now} saving={true} blocked={false} error={null} alert={null} onAlert={noop}
        onChange={noop} onSave={noop} onDelete={noop} onCancel={noop} />,
    );
    expect(feet).not.toContain("How much of the person");
    expect(feet).toContain("Saving");
  });
});

describe("permit badge", () => {
  const OTHER: Zone = { id: "z2", name: "Store", polygon: [{ x: 0.5, y: 0.6 }, { x: 0.7, y: 0.4 }, { x: 0.6, y: 0.9 }], min_people: 0, max_people: 0, purpose: "restricted" };
  it("shows Permit open only on zones with an open permit", () => {
    const html = renderToStaticMarkup(<ZoneList zones={[OTHER]} permitZones={new Set([OTHER.id])} selectedId={null} canManage busy={false} onSelect={noop} onDelete={noop} />);
    expect(html).toContain("Permit open");
    expect(renderToStaticMarkup(<ZoneList zones={[OTHER]} permitZones={new Set()} selectedId={null} canManage busy={false} onSelect={noop} onDelete={noop} />)).not.toContain("Permit open");
  });
});

describe("guided zone steps", () => {
  const fetchMock = vi.fn<typeof fetch>();
  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
  });
  it("offers seven purposes, one line each", () => {
    const html = renderToStaticMarkup(<PurposePicker value={null} onPick={noop} />);
    expect(html.match(/<button/g)).toHaveLength(7);
    for (const text of ["Nobody is allowed in. Alert when someone enters.", "People may pass but not stand.", "Alert when exactly one person is there.", "Not your area. People here are never counted."]) {
      expect(html).toContain(text);
    }
  });
  it("asks for a number only where the purpose needs one, and the alert only for new zones", () => {
    const props = { counting: COUNTING_FALLBACK, saving: false, blocked: false, error: null, onAlert: noop, onChange: noop, onSave: noop, onDelete: noop, onCancel: noop };
    const capacity = renderToStaticMarkup(<ZoneForm {...props} draft={{ ...newDraft("capacity"), name: "Hall" }} alert={true} hint={{ text: "Usually 2 to 5 people", use: 8 }} />);
    for (const text of ["At most how many people", "Also alert me", "Usually 2 to 5 people", "Use 8"]) expect(capacity).toContain(text);
    const watch = renderToStaticMarkup(<ZoneForm {...props} draft={newDraft("watch")} alert={true} />);
    expect(watch).not.toContain("how many people");
    expect(watch).not.toContain("Also alert me");
    const existing = renderToStaticMarkup(<ZoneForm {...props} draft={draftOf(zone)} alert={null} onChangeShape={noop} onChangePurpose={noop} />);
    expect(existing).not.toContain("Also alert me");
    for (const text of ["Change shape", "Change purpose", "At least how many people"]) expect(existing).toContain(text);
  });
  it("starts each purpose with a sensible alert", () => {
    expect(alertRule("staffed", "z", "Post", 2)).toMatchObject({ compare: "lt", value: 2, for_seconds: 300, severity: "medium" });
    expect(alertRule("keep_clear", "z", "Exit", 1)).toMatchObject({ compare: "gt", value: 0, for_seconds: 120 });
    expect(alertRule("no_lone", "z", "Lab", 1)).toMatchObject({ compare: "eq", value: 1, severity: "high" });
    expect(alertRule("capacity", "z", "Hall", 8)).toMatchObject({ compare: "gt", value: 8, for_seconds: 60 });
    expect(alertRule("watch", "z", "Hall", 1)).toBeNull();
    expect(alertRule("ignore", "z", "Road", 1)).toBeNull();
  });
  it("suggests a name that is not taken yet", () => {
    expect(suggestName("restricted", "Gate", [])).toBe("Restricted area on Gate");
    expect(suggestName("restricted", "Gate", ["Restricted area on Gate"])).toBe("Restricted area on Gate 2");
  });
  it("turns the history into a plain line and a number to use", async () => {
    const typical = { days: 7, known_share: 0.9, enough: true, p50: 2, p90: 5, max: 7 };
    expect(typicalHint("capacity", typical)).toEqual({ text: "Usually 2 to 5 people, at most 7 seen (last 7 days).", use: 8 });
    expect(typicalHint("staffed", typical)?.use).toBe(2);
    expect(typicalHint("capacity", { ...typical, enough: false })).toEqual({ text: "Not enough data yet.", use: null });
    fetchMock.mockResolvedValueOnce(reply(typical));
    expect(await fetchTypical("z1")).toEqual(typical);
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/zones/z1/typical?days=7");
  });
});
