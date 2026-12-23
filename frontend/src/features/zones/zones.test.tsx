import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  addCorner, canSave, closesShape, draftOf, finishShape, labelSpot, listOrder, moveCorner, newDraft, nobodyZones, overlapShare, removeCorner,
  rulesUsingZone, suggestName, toFraction, zoneBody, zoneChanged, zoneTone, type Draft, type Zone,
} from "./editor";
import { COUNTING_FALLBACK, deleteZone, fetchCounting, saveCounting, saveZone } from "./queries";
import { ZoneCanvas } from "./zone-canvas";
import { ZoneForm } from "./zone-form";
import { ZoneList } from "./zone-list";

const HTTP_OK = 200;
const HTTP_REFUSED = 422;
const noop = (): void => undefined;
const SQUARE = [{ x: 0.1, y: 0.1 }, { x: 0.9, y: 0.1 }, { x: 0.9, y: 0.9 }];

const reply = (data: unknown, status = HTTP_OK): Response =>
  new Response(JSON.stringify(status === HTTP_OK ? { data, error: null } : { data: null, error: data }), { status });

const zone: Zone = { id: "z1", name: "Packing", polygon: SQUARE, ignored: false };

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
  it("sends a new zone with POST: only the area, its name and whether it is ignored", async () => {
    fetchMock.mockResolvedValueOnce(reply(zone));
    await saveZone("c1", draft());
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/v1/zones");
    expect(init?.method).toBe("POST");
    expect(JSON.parse(String(init?.body))).toEqual({ camera_id: "c1", name: "Bay", polygon: SQUARE, ignored: false });
  });
  it("sends an existing zone with PATCH", async () => {
    fetchMock.mockResolvedValueOnce(reply(zone));
    await saveZone("c1", { ...draftOf(zone), ignored: true });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/v1/zones/z1");
    expect(init?.method).toBe("PATCH");
    expect(JSON.parse(String(init?.body)).ignored).toBe(true);
    expect(zoneBody(draft())).toEqual({ name: "Bay", polygon: SQUARE, ignored: false });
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
  const OTHER: Zone = { id: "z2", name: "Store", polygon: [{ x: 0.5, y: 0.6 }, { x: 0.7, y: 0.4 }, { x: 0.6, y: 0.9 }], ignored: false };
  it("puts the name chip at the top-left of the shape", () => {
    expect(labelSpot(OTHER.polygon)).toEqual({ x: 0.5, y: 0.4 });
    expect(labelSpot([])).toEqual({ x: 0, y: 0 });
  });
  it("draws every area in one colour, red where a rule says nobody is allowed, grey when ignored", () => {
    expect(zoneTone(zone, false)).toBe("normal");
    expect(zoneTone(OTHER, true)).toBe("nobody");
    expect(zoneTone({ ignored: true }, true)).toBe("ignore");
    const rules = [
      { measure: "people_in_zone", compare: "gt", value: 0, zone_ids: ["z2"] },
      { measure: "people_in_zone", compare: "gt", value: 5, zone_ids: ["z1"] },
      { measure: "people_still_in_zone", compare: "gt", value: 0, zone_ids: ["z1"] },
    ];
    expect([...nobodyZones(rules)]).toEqual(["z2"]);
  });
  it("draws Ignore areas hatched and lists them last", () => {
    const road: Zone = { ...OTHER, id: "z3", name: "Road", ignored: true };
    const html = renderToStaticMarkup(<ZoneCanvas pictureUrl={null} zones={[road]} selectedId={null} polygon={[]} tone="normal" drawing={false} feet={[]} onChange={noop} />);
    expect(html).toContain("url(#zone-ignore-hatch)");
    expect(listOrder([road, OTHER]).map((z) => z.name)).toEqual(["Store", "Road"]);
    const list = renderToStaticMarkup(<ZoneList zones={[road]} cameraName="Gate" selectedId={null} canManage busy={false} onSelect={noop} onDelete={noop} />);
    for (const text of ["Ignored", "People here are never counted."]) expect(list).toContain(text);
    expect(list).not.toContain("rule");
    expect(list).not.toContain("opacity-60");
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
  it("suggests a plain name that is not taken yet", () => {
    expect(suggestName("Area", [])).toBe("Area 1");
    expect(suggestName("Area", ["Area 1", "Area 2"])).toBe("Area 3");
  });
  it("finds the rules that use a zone", () => {
    const rules = [{ name: "A", zone_ids: ["z1"] }, { name: "B", zone_ids: ["z2"] }];
    expect(rulesUsingZone(rules, "z2").map((r) => r.name)).toEqual(["B"]);
    expect(rulesUsingZone(rules, "z9")).toEqual([]);
  });
  it("knows when only the counting mode changed", () => {
    expect(zoneChanged({ ...draftOf(zone), countBy: "body" }, zone)).toBe(false);
    expect(zoneChanged({ ...draftOf(zone), name: "Bay" }, zone)).toBe(true);
    expect(zoneChanged({ ...draftOf(zone), ignored: true }, zone)).toBe(true);
    expect(zoneChanged(newDraft(), undefined)).toBe(true);
  });
  it("turns the percent typed into a share in range", () => {
    expect(overlapShare("30", 0.05, 1)).toBe(0.3);
    expect(overlapShare("2", 0.05, 1)).toBeNull();
    expect(overlapShare("", 0.05, 1)).toBeNull();
  });
  it("draws every saved zone with its name and dims them while one is open", () => {
    const html = renderToStaticMarkup(
      <ZoneCanvas pictureUrl={null} zones={[zone, OTHER]} nobody={new Set(["z2"])} selectedId="z1" polygon={SQUARE} tone="normal" drawing={false} feet={[]} onChange={noop} />,
    );
    expect(html).toContain("Store");
    expect(html).toContain("stroke-bad");
    expect(html).toContain("stroke-forest");
    expect(html).toContain("opacity-40");
    expect(html.match(/<polygon/g)).toHaveLength(2);
  });
  it("lists zones with name, camera and a link to their rules, or says how to start", () => {
    const html = renderToStaticMarkup(<ZoneList zones={[OTHER]} cameraName="Gate" ruleCounts={new Map([["z2", 2]])} selectedId={null} canManage busy={false} onSelect={noop} onDelete={noop} />);
    for (const text of ["Store", "Gate", "2 rules", "/rules?zone=z2", "Delete Store"]) expect(html).toContain(text);
    for (const text of ["Restricted", "Nobody allowed"]) expect(html).not.toContain(text);
    const bare = renderToStaticMarkup(<ZoneList zones={[OTHER]} cameraName="Gate" selectedId={null} canManage busy={false} onSelect={noop} onDelete={noop} />);
    expect(bare).toContain("Add a rule for this zone");
    expect(bare).toContain("/rules?zone=z2&amp;add=1");
    const empty = renderToStaticMarkup(<ZoneList zones={[]} cameraName="Gate" selectedId={null} canManage busy={false} onSelect={noop} onDelete={noop} />);
    for (const text of ["No zones on this camera yet", "Draw an area on the camera picture, then add a rule to say what should happen there."]) expect(empty).toContain(text);
  });
  it("says why delete cannot be pressed while saving", () => {
    const html = renderToStaticMarkup(<ZoneList zones={[OTHER]} cameraName="Gate" selectedId={null} canManage busy onSelect={noop} onDelete={noop} />);
    expect(html).toContain('title="Please wait, saving."');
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
      <ZoneForm draft={{ ...draftOf(zone), countBy: "body" }} counting={now} saving={false} blocked={false} error={null}
        onChange={noop} onSave={noop} onDelete={noop} onCancel={noop} />,
    );
    for (const text of ["How a person counts as inside", "Feet inside", "Any part of the body", "How much of the person must be inside"]) expect(html).toContain(text);
    const feet = renderToStaticMarkup(
      <ZoneForm draft={draftOf(zone)} counting={now} saving={true} blocked={false} error={null}
        onChange={noop} onSave={noop} onDelete={noop} onCancel={noop} />,
    );
    expect(feet).not.toContain("How much of the person");
    expect(feet).toContain("Saving");
  });
});

describe("permit badge", () => {
  const OTHER: Zone = { id: "z2", name: "Store", polygon: [{ x: 0.5, y: 0.6 }, { x: 0.7, y: 0.4 }, { x: 0.6, y: 0.9 }], ignored: false };
  it("shows Permit open only on zones with an open permit", () => {
    const html = renderToStaticMarkup(<ZoneList zones={[OTHER]} cameraName="Gate" permitZones={new Set([OTHER.id])} selectedId={null} canManage busy={false} onSelect={noop} onDelete={noop} />);
    expect(html).toContain("Permit open");
    expect(renderToStaticMarkup(<ZoneList zones={[OTHER]} cameraName="Gate" permitZones={new Set()} selectedId={null} canManage busy={false} onSelect={noop} onDelete={noop} />)).not.toContain("Permit open");
  });
});

describe("zone panel", () => {
  const props = { counting: COUNTING_FALLBACK, saving: false, blocked: false, error: null, onChange: noop, onSave: noop, onDelete: noop, onCancel: noop };
  it("asks only for a name, with counting and Ignore folded under More options", () => {
    const html = renderToStaticMarkup(<ZoneForm {...props} draft={{ ...newDraft(), name: "Hall", polygon: SQUARE }} />);
    for (const text of ["Name", "More options", "How a person counts as inside", "Ignore this area", "People here are never counted."]) expect(html).toContain(text);
    for (const text of ["Restricted", "Keep clear", "Also alert me", "how many people"]) expect(html).not.toContain(text);
  });
  it("says why Save cannot be pressed, in words and in the title", () => {
    const html = renderToStaticMarkup(<ZoneForm {...props} draft={{ ...newDraft(), polygon: SQUARE }} />);
    expect(html).toContain("Type a name to save.");
    expect(html).toContain('title="Type a name to save."');
    const pending = renderToStaticMarkup(<ZoneForm {...props} blocked draft={draftOf(zone)} />);
    expect(pending).toContain("Publish or undo the waiting changes first.");
  });
  it("offers Change shape when editing a zone", () => {
    expect(renderToStaticMarkup(<ZoneForm {...props} draft={draftOf(zone)} onChangeShape={noop} />)).toContain("Change shape");
  });
});
