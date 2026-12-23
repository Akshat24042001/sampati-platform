import { describe, expect, it } from "vitest";
import { START, behind, nextSync } from "./sync";

const T0 = 1_000_000;

describe("camera sync note", () => {
  it("is quiet when cameras run the published version", () => {
    expect(nextSync(START, { wait_seconds: 30, published: 3, loaded: 3 }, T0)).toEqual(START);
  });
  it("is behind when nothing was loaded or an older version runs", () => {
    expect(behind({ wait_seconds: 30, published: 3, loaded: null })).toBe(true);
    expect(behind({ wait_seconds: 30, published: 3, loaded: 2 })).toBe(true);
    expect(behind({ wait_seconds: 30, published: null, loaded: null })).toBe(false);
  });
  it("says Updated once vision catches up", () => {
    const waiting = nextSync(START, { wait_seconds: 30, published: 4, loaded: 3 }, T0);
    expect(waiting.note).toBeNull();
    expect(nextSync(waiting, { wait_seconds: 30, published: 4, loaded: 4 }, T0 + 5000).note).toBe("updated");
  });
  it("says late after 30 seconds", () => {
    const waiting = nextSync(START, { wait_seconds: 30, published: 4, loaded: 3 }, T0);
    expect(nextSync(waiting, { wait_seconds: 30, published: 4, loaded: 3 }, T0 + 30_000 + 1).note).toBe("late");
  });
});
