import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { AlertAppRow, sends, type AlertApp } from "./alert-apps";
import { canReset, groupSettings, matchesQuery, sectionGroups, sectionOf, isChanged, locked, needsReason, parseValue, TABS, tabOf, type Setting } from "./logic";
import { SettingRow } from "./setting-row";
import { SettingsTabs } from "./settings-tabs";

const noop = (): void => undefined;
const setting = (over: Partial<Setting> = {}): Setting =>
  ({
    key: "camera.checks_per_second", label: "Checks per second", help: "How many pictures.", type: "int", value: 2,
    source: "default", default: 2, minimum: 1, maximum: 10, choices: [], levels: ["site", "camera"],
    permission: "admin", kind: "immediate", risky: false, ...over,
  }) as Setting;
const row = (s: Setting, role = "Owner", failed = false) =>
  renderToStaticMarkup(<SettingRow setting={s} role={role} busy={false} failed={failed} onSave={noop} onReset={noop} />);

describe("settings list", () => {
  it("groups site-level settings by area and skips the rest", () => {
    const groups = groupSettings([
      setting(), setting({ key: "camera.read_timeout_seconds" }), setting({ key: "zone.type", levels: ["zone"] }),
      setting({ key: "health.x" }),
    ]);
    expect(groups.map((g) => [g.area, g.items.length])).toEqual([["camera", 2], ["health", 1]]);
  });
  it("marks changed values and allows reset only for site values", () => {
    expect(isChanged(setting())).toBe(false);
    expect(isChanged(setting({ source: "site" }))).toBe(true);
    expect(canReset(setting({ source: "site" }))).toBe(true);
    expect(canReset(setting({ source: "camera" }))).toBe(false);
  });
});

describe("settings sections and search", () => {
  const all = [
    setting(), setting({ key: "health.x", label: "Camera frozen" }), setting({ key: "alert.telegram_enabled", label: "Telegram on", type: "bool" }),
    setting({ key: "still.window_seconds", label: "Window" }), setting({ key: "zone.type", levels: ["zone"] }),
  ];
  it("puts areas into sections in a fixed order and skips empty ones", () => {
    expect(sectionOf("health")).toBe("cameras");
    expect(sectionOf("unknown_area")).toBe("system");
    expect(sectionGroups(all).map((g) => [g.section, g.items.length])).toEqual([["cameras", 2], ["still", 1], ["alerts", 1]]);
  });
  it("filters by label or key, ignoring case", () => {
    expect(matchesQuery(setting(), "  CHECKS ")).toBe(true);
    expect(matchesQuery(setting(), "telegram")).toBe(false);
    expect(sectionGroups(all, "telegram").map((g) => g.section)).toEqual(["alerts"]);
    expect(sectionGroups(all, "nothing here")).toEqual([]);
  });
});

describe("settings row", () => {
  it("shows label, range and no badge or reset for a default value", () => {
    const html = row(setting());
    expect(html).toContain("Checks per second");
    expect(html).toContain("1 to 10");
    expect(html).toContain("How many pictures.");
    expect(html).not.toContain("Changed");
    expect(html).not.toContain("Reset to default");
  });
  it("shows a yes or no setting as a labelled switch", () => {
    const html = row(setting({ type: "bool", value: true, label: "Telegram on" }));
    expect(html).toContain('role="switch"');
    expect(html).toContain('aria-checked="true"');
    expect(html).toContain('aria-label="Telegram on"');
  });
  it("shows Changed and Reset for a site value", () => {
    const html = row(setting({ source: "site", value: 5 }));
    expect(html).toContain("Changed");
    expect(html).toContain("Reset to default");
  });
  it("is read only for an Admin on an Owner-only setting", () => {
    const owner = setting({ permission: "owner" });
    expect(locked(owner, "Admin")).toBe(true);
    expect(locked(owner, "Owner")).toBe(false);
    const html = row(owner, "Admin");
    expect(html).toContain("Owner only");
    expect(html).toContain("disabled");
    expect(html).not.toContain(">Save<");
  });
  it("asks for a reason on a risky setting and shows a save failure", () => {
    const risky = setting({ risky: true });
    expect(needsReason(risky, " ")).toBe(true);
    expect(needsReason(risky, "demo")).toBe(false);
    expect(row(risky)).toContain("Reason");
    expect(row(setting(), "Owner", true)).toContain("Could not save");
  });
});

describe("checking what was typed", () => {
  it("accepts numbers inside the range only", () => {
    const s = setting();
    expect(parseValue(s, "5")).toBe(5);
    expect(parseValue(s, "0")).toBeNull();
    expect(parseValue(s, "11")).toBeNull();
    expect(parseValue(s, "")).toBeNull();
    expect(parseValue(s, "2.5")).toBeNull();
    expect(parseValue(setting({ type: "float" }), "2.5")).toBe(2.5);
  });
  it("handles on or off and choices", () => {
    expect(parseValue(setting({ type: "bool" }), "false")).toBe(false);
    const e = setting({ type: "enum", choices: ["sub", "main"] });
    expect(parseValue(e, "main")).toBe("main");
    expect(parseValue(e, "other")).toBeNull();
  });
});

describe("settings tabs", () => {
  it("opens General when the address asks for nothing or for a tab that is not there", () => {
    expect([tabOf(null), tabOf("nope"), tabOf("alerts")]).toEqual(["general", "general", "alerts"]);
  });

  it("marks only the open tab, and none while searching", () => {
    const html = renderToStaticMarkup(<SettingsTabs tabs={[...TABS]} active="alerts" onPick={() => undefined} />);
    expect(html.match(/role="tab"/g)).toHaveLength(TABS.length);
    expect(html.match(/aria-selected="true"/g)).toHaveLength(1);
    const searching = renderToStaticMarkup(<SettingsTabs tabs={[...TABS]} active={null} onPick={() => undefined} />);
    expect(searching).not.toContain('aria-selected="true"');
    expect(searching.match(/tabindex="0"/g)).toHaveLength(1);
  });
});

describe("alert apps", () => {
  const draw = (app: AlertApp) =>
    renderToStaticMarkup(<AlertAppRow app={app} busy={false} testing={false} onSwitch={() => undefined} onTest={() => undefined} />);

  it("locks an app until its details are filled in, and says who to contact", () => {
    const html = draw({ app: "whatsapp", enabled: true, ready: false });
    expect(html).toContain("Not set up yet");
    expect(html).toContain("Contact Aivaura");
    expect(html).not.toMatch(/SAMPATI_|dev\.env/);
    expect(html).toContain('disabled=""');
    expect(html).toContain('aria-checked="false"');
    expect(html).not.toContain("Send a test");
  });

  it("can be switched and tested once it is ready", () => {
    const html = draw({ app: "whatsapp", enabled: true, ready: true });
    expect(html).toContain('aria-checked="true"');
    expect(html).toContain("Send a test");
    expect(html).not.toContain('disabled=""');
    expect(sends({ app: "telegram", enabled: false, ready: true })).toBe(false);
  });
});
