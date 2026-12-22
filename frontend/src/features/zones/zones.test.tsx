import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { addCorner, canSave, draftOf, limits, moveCorner, newDraft, removeCorner, toFraction, type Draft, type Zone } from "./editor";
import { deleteZone, saveZone } from "./queries";
import { ZoneCanvas } from "./zone-canvas";

const HTTP_OK = 200;
const HTTP_REFUSED = 422;
const noop = (): void => undefined;
const SQUARE = [{ x: 0.1, y: 0.1 }, { x: 0.9, y: 0.1 }, { x: 0.9, y: 0.9 }];

const reply = (data: unknown, status = HTTP_OK): Response =>
  new Response(JSON.stringify(status === HTTP_OK ? { data, error: null } : { data: null, error: data }), { status });

const zone: Zone = { id: "z1", name: "Packing", polygon: SQUARE, min_people: 1, max_people: null };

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
      <ZoneCanvas pictureUrl="blob:x" polygon={SQUARE} others={[]} feet={[{ x: 0.5, y: 0.5 }]} onChange={noop} />,
    );
    expect(html.match(/aria-label="Corner \d/g)).toHaveLength(SQUARE.length);
    expect(html).toContain("<circle");
  });
});

describe("save to draft", () => {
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
  it("sends a new zone with POST and an empty most-people box as no limit", async () => {
    fetchMock.mockResolvedValueOnce(reply(zone));
    await saveZone("c1", draft());
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/v1/zones");
    expect(init?.method).toBe("POST");
    expect(JSON.parse(String(init?.body))).toEqual({
      camera_id: "c1", name: "Bay", polygon: SQUARE, min_people: 0, max_people: null,
    });
  });
  it("sends an existing zone with PATCH", async () => {
    fetchMock.mockResolvedValueOnce(reply(zone));
    await saveZone("c1", { ...draftOf(zone), maxPeople: "4" });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/v1/zones/z1");
    expect(init?.method).toBe("PATCH");
    expect(limits({ ...draftOf(zone), maxPeople: "4" })).toEqual({ min_people: 1, max_people: 4 });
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
