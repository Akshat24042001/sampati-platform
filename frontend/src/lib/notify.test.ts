import { describe, expect, it } from "vitest";
import { confirmAction, currentNotices, dismiss, expire, notify, NOTICE_ACTION_MS, NOTICE_MS } from "./notify";

describe("messages after actions", () => {
  it("shows a message and drops it when its time is up", () => {
    const id = notify("Zone deleted");
    expect(currentNotices().some((n) => n.id === id)).toBe(true);
    expire(Date.now() + NOTICE_MS + 1);
    expect(currentNotices().some((n) => n.id === id)).toBe(false);
  });
  it("keeps a message with Undo longer", () => {
    const id = notify("Zone deleted", "ok", { label: "Undo", run: () => undefined });
    expire(Date.now() + NOTICE_MS + 1);
    expect(currentNotices().some((n) => n.id === id)).toBe(true);
    expire(Date.now() + NOTICE_ACTION_MS + 1);
    expect(currentNotices().some((n) => n.id === id)).toBe(false);
  });
  it("can be closed by hand", () => {
    const id = notify("Saved");
    dismiss(id);
    expect(currentNotices().some((n) => n.id === id)).toBe(false);
  });
});

describe("confirm before deleting", () => {
  it("a second question answers the first with no", async () => {
    const first = confirmAction({ title: "Delete zone A?", confirm: "Delete" });
    void confirmAction({ title: "Delete zone B?", confirm: "Delete" });
    await expect(first).resolves.toBe(false);
  });
});
