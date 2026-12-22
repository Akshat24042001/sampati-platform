import { beforeEach, describe, expect, it, vi } from "vitest";
import { applyChange, pendingText, plainError, undoTarget } from "./apply";

const reply = (data: unknown, status = 200): Response =>
  new Response(JSON.stringify(status < 400 ? { data, error: null } : { data: null, error: data }), { status });
const VERSION = { number: 8, status: "published", note: "x", created_by: "a", created_at: "", published_by: "a", published_at: "", in_use: true };

describe("instant save", () => {
  const fetchMock = vi.fn<typeof fetch>();
  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
  });

  it("undo goes back to the setup in use before", () => {
    expect(undoTarget(7, 8)).toBe(7);
    expect(undoTarget(null, 1)).toBeNull();
    expect(undoTarget(8, 8)).toBeNull();
  });
  it("names the rule that still uses a removed zone", () => {
    expect(plainError("The rule No movement on the office floor points at a zone that was removed. Change or delete it."))
      .toBe("The rule No movement on the office floor uses this zone. Change or delete that rule first.");
    expect(plainError("Something else.")).toBe("Something else.");
  });
  it("says the waiting changes in plain words", () => {
    const text = pendingText({ base: 7, draft: 8, changes: [{ kind: "zone", key: "z", name: "Office floor", change: "removed", fields: [] }] });
    expect(text).toBe("Zone Office floor removed");
  });
  it("changes, then publishes with a note, and gives the undo point", async () => {
    fetchMock
      .mockResolvedValueOnce(reply({ base: 7, draft: null, changes: [] }))
      .mockResolvedValueOnce(reply(VERSION));
    const change = vi.fn(async () => "zone");
    const out = await applyChange(change, "Zone Pantry door saved");
    expect(out).toEqual({ result: "zone", undoTo: 7 });
    const [url, init] = fetchMock.mock.calls[1];
    expect(url).toBe("/api/v1/versions/draft/publish");
    expect(JSON.parse(String(init?.body))).toEqual({ note: "Zone Pantry door saved" });
  });
  it("refuses while old unsaved changes wait, and changes nothing", async () => {
    fetchMock.mockResolvedValueOnce(reply({ base: 7, draft: 8, changes: [] }));
    const change = vi.fn(async () => "zone");
    await expect(applyChange(change, "n")).rejects.toThrow("unsaved changes from before");
    expect(change).not.toHaveBeenCalled();
  });
  it("throws the change away when publishing is refused, and says why plainly", async () => {
    fetchMock
      .mockResolvedValueOnce(reply({ base: 7, draft: null, changes: [] }))
      .mockResolvedValueOnce(reply("The rule Night watch points at a zone that was removed. Change or delete it.", 409))
      .mockResolvedValueOnce(reply(null));
    await expect(applyChange(async () => null, "n")).rejects.toThrow("The rule Night watch uses this zone.");
    expect(fetchMock.mock.calls[2][0]).toBe("/api/v1/versions/draft");
    expect(fetchMock.mock.calls[2][1]?.method).toBe("DELETE");
  });
});
