import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { ChangeList } from "./changes-screen";
import { DetailPanel } from "./detail-panel";
import { apiQuery, differences, sentence, type Entry } from "./logic";

// Panels are drawn through a portal into the page. There is no page here, so draw them in place.
vi.mock("react-dom", async (original) => ({ ...(await original<typeof import("react-dom")>()), createPortal: (node: unknown) => node }));

const make = (over: Partial<Entry> = {}): Entry => ({
  id: "e1", created_at: "2026-12-23T08:00:00Z", site_id: null, actor_user_id: "u1", actor_label: "asha",
  action: "rule.update", entity_type: "rule", entity_id: "r1", source_ip: null, reason: null,
  old_value: { name: "Working needs at least 2 people", seconds: 30 },
  new_value: { name: "Working needs at least 2 people", seconds: 60 },
  ...over,
});
const noop = (): void => undefined;

describe("change log words", () => {
  it("says who did what to what", () => {
    expect(sentence(make())).toBe("asha changed rule 'Working needs at least 2 people'");
    expect(sentence(make({ actor_label: "system:alerts", action: "alert_job.sent", old_value: null, new_value: {} })))
      .toBe("Sampati sent an alert message");
    expect(sentence(make({ action: "thing.done", old_value: null, new_value: null }))).toBe("asha did thing done");
  });

  it("lists only what changed", () => {
    expect(differences(make())).toEqual([{ key: "seconds", before: "30", after: "60" }]);
  });

  it("names settings, fields and stored words in plain words", () => {
    const entry = make({
      action: "setting.set", entity_type: "setting", entity_id: "look.language",
      old_value: { level: "site", value: "en" }, new_value: { level: "site", value: "kn" },
    });
    expect(sentence(entry, new Map([["look.language", "Language"]]))).toBe("asha changed setting 'Language'");
    expect(sentence(entry)).toBe("asha changed setting 'look.language'");
    expect(differences(entry)).toEqual([{ key: "value", before: "English", after: "ಕನ್ನಡ" }]);
    const rule = make({
      old_value: null,
      new_value: { name: "high", for_seconds: 30, compare: "gt", snapshot: "a-b-c", window: { days: [0, 6], start: "22:00" } },
    });
    expect(differences(rule).map((d) => [d.key, d.after])).toEqual([
      ["name", "high"], ["for (seconds)", "30"], ["compare", "more than"], ["hours days", "Mon, Sun"], ["hours start", "22:00"],
    ]);
  });

  it("has words for every kind of entry the server writes", () => {
    for (const action of ["alert_test.send", "catchup.create", "catchup.done", "catchup.failed", "catchup.told", "incident.create", "incident.repeat", "incident.auto_resolve"]) {
      expect(sentence(make({ action }))).not.toContain("asha did");
    }
  });

  it("never shows secrets", () => {
    const entry = make({
      old_value: null,
      new_value: {
        password: "hunter2", refresh_token: "abc", stream_url: "x", rtsp: "rtsp://a:b@10.0.0.2/1",
        nested: { secret: "s3", source: "http://me:pw@host/x" }, changed: ["password"],
      },
    });
    const shown = JSON.stringify(differences(entry));
    for (const secret of ["hunter2", "abc", "a:b@", "s3", "me:pw"]) expect(shown).not.toContain(secret);
    expect(shown).toContain("password");
  });

  it("asks the server with the filters and whole local days", () => {
    const q = new URLSearchParams(apiQuery({ from: "2026-12-01", to: "2026-12-02", person: "u1", type: "rule" }, 2));
    expect([q.get("page"), q.get("actor_user_id"), q.get("entity_type")]).toEqual(["2", "u1", "rule"]);
    expect(q.get("date_to")).toBe(new Date("2026-12-03T00:00:00").toISOString());
  });
});

describe("change log screen", () => {
  it("lists entries and says when there are none", () => {
    expect(renderToStaticMarkup(<ChangeList entries={[make()]} onOpen={noop} />)).toContain("changed rule");
    expect(renderToStaticMarkup(<ChangeList entries={[]} onOpen={noop} />)).toContain("No changes found");
  });

  it("shows before and after in a panel", () => {
    vi.stubGlobal("document", {});
    const html = renderToStaticMarkup(<DetailPanel entry={make()} onClose={noop} />);
    vi.unstubAllGlobals();
    expect(html).toContain('role="dialog"');
    for (const text of ["seconds", "30", "60"]) expect(html).toContain(text);
  });
});
