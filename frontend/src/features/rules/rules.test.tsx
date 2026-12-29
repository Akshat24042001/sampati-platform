import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { valueText } from "./changes";
import { ChangeList } from "./change-list";
import { CameraWatch, cameraRuleBody, notCovered } from "./camera-watch";
import { RuleActions } from "./rule-actions";
import { isOn, shown, StatusBadge, summaryText } from "./rule-status";
import { RuleBuilder } from "./rule-builder";
import { applyTemplate, bodyOf, comparesFor, durationText, emptyForm, formOf, fullSentence, measureChange, problem, sentence, STILL_MEASURE, type Rule, type RuleForm } from "./sentence";
import { limitDefaults, limitsOf, STILL_VALUES } from "./limits";
import { zoneChoices } from "./queries";
import type { Setting } from "@/features/settings/logic";
import { crossesMidnight, daysText, windowText } from "./window";

const noop = (): void => undefined;
const ZONES = [{ id: "z1", name: "Store" }];

describe("templates", () => {
  it("nobody allowed alerts when anyone is inside for 1 second, high", () => {
    const form = applyTemplate(emptyForm("z1"), "restricted", "Store");
    expect(form).toMatchObject({ compare: "gt", value: "0", duration: "1", unit: "s", severity: "high", zoneId: "z1" });
    expect(form.name).toBe("Nobody allowed in Store");
    expect(sentence(form, "Store")).toBe("When people in Store are more than 0 for 1 s, alert with high priority");
  });
  it("must be staffed waits 5 minutes with fewer than 1, medium", () => {
    const body = bodyOf(applyTemplate(emptyForm("z1"), "staffed", "Store"), "Store");
    expect(body).toMatchObject({ measure: "people_in_zone", zone_ids: ["z1"], compare: "lt", value: 1, for_seconds: 300, severity: "medium" });
  });
  it("keep clear lets people pass: more than 0 for 2 minutes, medium", () => {
    const form = applyTemplate(emptyForm("z1"), "keep_clear", "Exit");
    expect(bodyOf(form, "Exit")).toMatchObject({ compare: "gt", value: 0, for_seconds: 120, severity: "medium" });
    expect(form.name).toBe("Keep Exit clear");
  });
  it("no working alone is exactly 1 for 2 minutes, high", () => {
    expect(bodyOf(applyTemplate(emptyForm("z1"), "no_lone", "Lab"), "Lab")).toMatchObject({ compare: "eq", value: 1, for_seconds: 120, severity: "high" });
  });
  it("too many people asks for the number before it can be saved", () => {
    const form = applyTemplate(emptyForm("z1"), "crowded", "Store");
    expect(form).toMatchObject({ compare: "gt", value: "" });
    expect(problem(form)).toBe("rules.badValue");
    expect(problem({ ...form, value: "8" })).toBeNull();
  });
  it("offers all seven starting points, each with a one-line hint", () => {
    const html = renderToStaticMarkup(
      <RuleBuilder form={emptyForm("z1")} zones={ZONES} saving={false} error={null} onChange={noop} onSave={noop} onDelete={noop} onCancel={noop} />,
    );
    for (const text of ["Nobody allowed", "Must be staffed", "Keep clear", "No working alone", "Too many people", "No movement", "Safety kit", "People may pass but not stand."]) expect(html).toContain(text);
  });
});

describe("people not moving", () => {
  it("No movement template is more than 0 for 30 seconds, medium", () => {
    const form = applyTemplate(emptyForm("z1"), "still", "Packing line");
    const body = bodyOf(form, "Packing line");
    expect(body).toMatchObject({ measure: "people_still_in_zone", zone_ids: ["z1"], compare: "gt", value: 0, for_seconds: 30, severity: "medium" });
    expect(sentence(form, "Packing line")).toBe("When people not moving in Packing line are more than 0 for 30 s, alert with medium priority");
  });
  it("takes seconds or minutes and shows them plainly", () => {
    expect(bodyOf({ ...emptyForm("z1"), duration: "5", unit: "s" }, "Store").for_seconds).toBe(5);
    expect(problem({ ...emptyForm("z1"), duration: "5", unit: "s" })).toBeNull();
    expect(durationText(0)).toBe("at once");
    expect(durationText(30)).toBe("for 30 s");
    expect(durationText(180)).toBe("for 3 min");
    expect(durationText(100)).toBe("for 100 s");
  });
  it("shows the measure and unit choices and the No movement button", () => {
    const html = renderToStaticMarkup(
      <RuleBuilder form={emptyForm("z1")} zones={ZONES} saving={false} error={null} onChange={noop} onSave={noop} onDelete={noop} onCancel={noop} />,
    );
    for (const text of ["people not moving in", "No movement", "seconds", "minutes"]) expect(html).toContain(text);
  });
});

describe("sentence builder", () => {
  it("blocks saving without a zone or with bad numbers", () => {
    expect(problem(emptyForm(""))).toBe("rules.needZone");
    expect(problem({ ...emptyForm("z1"), value: "1.5" })).toBe("rules.badValue");
    expect(problem({ ...emptyForm("z1"), duration: "-1" })).toBe("rules.badMinutes");
    expect(problem({ ...emptyForm("z1"), duration: "1441" })).toBe("rules.badMinutes");
    expect(problem(emptyForm("z1"))).toBeNull();
  });
  it("names an unnamed rule with its sentence and keeps seconds as minutes", () => {
    const body = bodyOf({ ...emptyForm("z1"), duration: "1.5" }, "Store");
    expect(body.for_seconds).toBe(90);
    expect(body.name).toBe("When people in Store are fewer than 1 for 1.5 min, alert with high priority");
  });
  it("reads a saved rule back into the sentence", () => {
    const rule: Rule = {
      given: true, enabled: true, rule_key: "r1", name: "Boiler", measure: "people_in_zone", zone_ids: ["z1"], camera_ids: [],
      compare: "lt", value: 1, for_seconds: 180, severity: "medium", cooldown_seconds: 60, permit: "any",
    };
    expect(formOf(rule)).toMatchObject({ id: "r1", duration: "3", unit: "min", value: "1" });
    expect(formOf(rule).limits.cooldown).toBe("1");
    expect(formOf({ ...rule, for_seconds: 30 })).toMatchObject({ duration: "30", unit: "s" });
    expect(bodyOf(formOf(rule), "Store").cooldown_seconds).toBe(60);
  });
  it("shows the dropdowns and the starting points", () => {
    const html = renderToStaticMarkup(
      <RuleBuilder form={emptyForm("z1")} zones={ZONES} saving={false} error={null} onChange={noop} onSave={noop} onDelete={noop} onCancel={noop} />,
    );
    for (const text of ["Nobody allowed", "Must be staffed", "Too many people", "fewer than", "Store"]) {
      expect(html).toContain(text);
    }
  });
});

describe("see changes and zone types", () => {
  it("puts values in plain words", () => {
    expect(valueText("max_people", null)).toBe("No limit");
    expect(valueText("polygon", [1, 2, 3])).toBe("3 corners");
    expect(valueText("compare", "gt")).toBe("more than");
  });
  it("lists a changed zone with before and after", () => {
    const html = renderToStaticMarkup(
      <ChangeList items={[{ kind: "zone", key: "z1", name: "Store", change: "changed", fields: [{ field: "max_people", old: null, new: 0 }] }]} />,
    );
    expect(html).toContain("People allowed");
    expect(html).toContain("No limit");
  });
});

describe("safety kit rule", () => {
  const KIT = [{ id: "h", name: "Helmet" }, { id: "v", name: "Safety vest" }];
  it("template is more than 0 for 30 seconds, high, and needs an item", () => {
    const form = applyTemplate(emptyForm("z1"), "ppe", "Line 2");
    expect(form).toMatchObject({ measure: "people_missing_ppe", compare: "gt", value: "0", duration: "30", unit: "s", severity: "high" });
    expect(problem(form)).toBe("rules.needItems");
    const body = bodyOf({ ...form, items: ["h"] }, "Line 2");
    expect(body).toMatchObject({ measure: "people_missing_ppe", items: ["h"], for_seconds: 30 });
    expect(bodyOf({ ...emptyForm("z1"), items: ["h"] }, "Store").items).toEqual([]);
  });
  it("shows the item choices only for the safety kit measure", () => {
    const form = { ...applyTemplate(emptyForm("z1"), "ppe", "Store"), items: ["v"] };
    const html = renderToStaticMarkup(
      <RuleBuilder form={form} zones={ZONES} kitItems={KIT} saving={false} error={null} onChange={noop} onSave={noop} onDelete={noop} onCancel={noop} />,
    );
    for (const text of ["people without safety kit in", "Helmet", "Safety vest", "Safety kit items", "is missing a ticked item for", "When anyone in Store is missing a ticked item for 30 s, alert with high priority"]) expect(html).toContain(text);
    expect(html).not.toContain(`aria-label="Compare"`);
    expect(html).not.toContain('type="checkbox" class="size');
    expect(html).toContain("sr-only");
    const plain = renderToStaticMarkup(
      <RuleBuilder form={emptyForm("z1")} zones={ZONES} kitItems={KIT} saving={false} error={null} onChange={noop} onSave={noop} onDelete={noop} onCancel={noop} />,
    );
    expect(plain).not.toContain("Safety kit items");
  });
  it("always saves more than 0, whatever an old rule had", () => {
    const old = { ...applyTemplate(emptyForm("z1"), "ppe", "Office"), items: ["h"], compare: "lt" as const, value: "3", duration: "3", unit: "min" as const };
    expect(bodyOf(old, "Office")).toMatchObject({ compare: "gt", value: 0, for_seconds: 180 });
  });
  it("switching to safety kit starts at more than 0 for 30 s; other switches keep the sentence", () => {
    expect(measureChange(emptyForm("z1"), "people_missing_ppe")).toEqual({ measure: "people_missing_ppe", compare: "gt", value: "0", duration: "30", unit: "s" });
    expect(measureChange(emptyForm("z1"), STILL_MEASURE)).toEqual({ measure: STILL_MEASURE });
  });
  it("reads saved items back", () => {
    const rule: Rule = {
      given: true, enabled: true, rule_key: "r2", name: "Helmets", measure: "people_missing_ppe", zone_ids: ["z1"], camera_ids: [], items: ["h"],
      compare: "gt", value: 0, for_seconds: 10, severity: "high", cooldown_seconds: 600, permit: "any",
    };
    expect(formOf(rule)).toMatchObject({ measure: "people_missing_ppe", items: ["h"] });
  });
});

describe("exactly, time windows and permits", () => {
  const night = { on: true, days: [0, 1, 2, 3, 4, 5], start: "22:00", end: "06:00" };
  it("offers exactly only for 1 or more and blocks exactly 0", () => {
    expect(comparesFor("0")).not.toContain("eq");
    expect(comparesFor("1")).toContain("eq");
    expect(problem({ ...emptyForm("z1"), compare: "eq", value: "0" })).toBe("rules.eqNeedsOne");
    const one = { ...emptyForm("z1"), compare: "eq" as const, value: "1", duration: "30", unit: "s" as const };
    expect(problem(one)).toBeNull();
    expect(sentence(one, "Tank")).toBe("When people in Tank are exactly 1 for 30 s, alert with high priority");
  });
  it("says days and times plainly, with next day past midnight", () => {
    expect(daysText([0, 1, 2, 3, 4, 5])).toBe("Mon to Sat");
    expect(daysText([0, 1, 2, 3, 4, 5, 6])).toBe("Every day");
    expect(daysText([5, 6])).toBe("Weekend");
    expect(daysText([0, 2, 4])).toBe("Mon, Wed, Fri");
    expect(windowText(night)).toBe("Mon to Sat, 22:00 to 06:00 next day");
    expect(windowText({ days: [0], start: "09:00", end: "17:00" })).toBe("Mon, 09:00 to 17:00");
    expect(crossesMidnight({ start: "09:00", end: "17:00" })).toBe(false);
  });
  it("sends the window and permit, and lists them in the sentence", () => {
    const form = { ...emptyForm("z1"), window: night, permit: "without" as const };
    expect(bodyOf(form, "Store")).toMatchObject({ window: { days: [0, 1, 2, 3, 4, 5], start: "22:00", end: "06:00" }, permit: "without" });
    expect(bodyOf(emptyForm("z1"), "Store").window).toBeNull();
    expect(fullSentence(form, "Store")).toBe(
      "When people in Store are fewer than 1 for 3 min, alert with high priority, Mon to Sat, 22:00 to 06:00 next day, only without a permit",
    );
    expect(problem({ ...form, window: { ...night, days: [] } })).toBe("rules.window.needDays");
  });
  it("reads a saved window and permit back", () => {
    const rule: Rule = {
      given: true, enabled: true, rule_key: "r3", name: "Night", measure: "people_in_zone", zone_ids: ["z1"], camera_ids: [],
      compare: "eq", value: 1, for_seconds: 30, severity: "high", cooldown_seconds: 600, permit: "with",
      window: { days: [0], start: "22:00", end: "06:00" },
    };
    expect(formOf(rule)).toMatchObject({ permit: "with", window: { on: true, days: [0], start: "22:00", end: "06:00" } });
  });
  it("shows the When and Permit parts, with day chips when times are picked", () => {
    const html = renderToStaticMarkup(
      <RuleBuilder form={{ ...emptyForm("z1"), window: night }} zones={ZONES} saving={false} error={null} onChange={noop} onSave={noop} onDelete={noop} onCancel={noop} />,
    );
    for (const text of ["Only at certain times", "Mon", "Sun", "Every day", "Ends next day", "Only when no permit is open", "Only while a permit is open"]) {
      expect(html).toContain(text);
    }
    const noZone = renderToStaticMarkup(
      <RuleBuilder form={emptyForm("")} zones={ZONES} saving={false} error={null} onChange={noop} onSave={noop} onDelete={noop} onCancel={noop} />,
    );
    expect(noZone).not.toContain("Only while a permit is open");
  });
});

describe("zone pickers", () => {
  it("leave out ignore areas and show each zone once with its first camera", () => {
    const got = zoneChoices([
      { camera: "Gate", zones: [{ id: "a", name: "Road", ignored: true }, { id: "b", name: "Store", ignored: false }] },
      { camera: "Yard", zones: [{ id: "b", name: "Store", ignored: false }, { id: "c", name: "Dock" }] },
    ]);
    expect(got).toEqual([{ id: "b", name: "Store", camera: "Gate", cameraId: "" }, { id: "c", name: "Dock", camera: "Yard", cameraId: "" }]);
  });
  it("label a zone with its camera", () => {
    const html = renderToStaticMarkup(
      <RuleBuilder form={emptyForm("z1")} zones={[{ id: "z1", name: "Store", camera: "Gate" }]} saving={false} error={null} onChange={noop} onSave={noop} onDelete={noop} onCancel={noop} />,
    );
    expect(html).toContain("Store · Gate");
    expect(html).toContain("Advanced (optional)");
  });
});

describe("alert limits and how still counts", () => {
  it("send empty boxes as null so the settings apply", () => {
    const body = bodyOf(emptyForm("z1"), "Store");
    expect(body).toMatchObject({ cooldown_seconds: null, clear_after_seconds: null, max_per_hour: null, still: null });
  });
  it("send own values, minutes as seconds, and a preset only on a not moving rule", () => {
    const form = { ...emptyForm("z1"), limits: { cooldown: "30", clearAfter: "90", maxPerHour: "2", still: { preset: "strict" as const, window: "", limit: "" } } };
    expect(bodyOf(form, "Store")).toMatchObject({ cooldown_seconds: 1800, clear_after_seconds: 90, max_per_hour: 2, still: null });
    const still: RuleForm = { ...form, measure: STILL_MEASURE };
    expect(bodyOf(still, "Store").still).toEqual(STILL_VALUES.strict);
    const custom: RuleForm = { ...still, limits: { ...form.limits, still: { preset: "custom" as const, window: "1", limit: "0.05" } } };
    expect(problem(custom)).toBe("rules.still.bad");
    expect(problem({ ...form, limits: { ...form.limits, maxPerHour: "0" } })).toBe("rules.badLimits");
  });
  it("read saved values back, a known pair as its preset", () => {
    const l = limitsOf({ cooldown_seconds: 600, clear_after_seconds: null, max_per_hour: 3, still: { window_seconds: 3, move_limit: 0.08 } });
    expect(l).toEqual({ cooldown: "10", clearAfter: "", maxPerHour: "3", still: { preset: "loose", window: "3", limit: "0.08" } });
    expect(limitDefaults([{ key: "rules.cooldown_minutes", value: 45 } as Setting]).cooldownMinutes).toBe(45);
    expect(limitDefaults(undefined)).toEqual({ cooldownMinutes: 30, clearAfterSeconds: 60 });
  });
});

describe("delete from the list", () => {
  const html = (blocked: boolean): string => renderToStaticMarkup(<RuleActions name="Store watch" blocked={blocked} busy={false} onEdit={noop} onDelete={noop} />);
  it("offers edit and delete on each rule", () => {
    expect(html(false)).toContain('aria-label="Delete rule Store watch"');
    expect(html(false)).not.toContain('disabled=""');
  });
  it("cannot delete while changes are waiting", () => {
    expect(html(true)).toContain('disabled=""');
  });
});

describe("rule status and the on/off switch", () => {
  const rules = [{ name: "a" }, { name: "b", enabled: false }, { name: "c", enabled: true }];
  it("counts a rule saved before the switch existed as on", () => {
    expect(isOn({})).toBe(true);
    expect(shown(rules, "on").map((r) => r.name)).toEqual(["a", "c"]);
    expect(shown(rules, "off").map((r) => r.name)).toEqual(["b"]);
    expect(shown(rules, "all")).toHaveLength(3);
  });
  it("says what each rule is doing in words", () => {
    expect(renderToStaticMarkup(<StatusBadge state="watching" />)).toContain("Watching now");
    expect(renderToStaticMarkup(<StatusBadge state="cannot_see" />)).toContain("see, check the camera");
  });
  it("sums up the list and leaves out empty groups", () => {
    expect(summaryText(["watching", "watching", "outside_hours", "off"])).toBe("2 watching now, 1 paused, 1 turned off");
    expect(summaryText([])).toBe("");
  });
  it("shows the switch change in plain words", () => {
    expect(valueText("enabled", false)).toBe("Off");
  });
});

describe("camera check", () => {
  const rule = { ...cameraRuleBody(["c1"]), rule_key: "k", zone_ids: [], camera_ids: ["c1"], items: [], enabled: true, permit: "any" as const, value: 1 } as unknown as Rule;
  const html = (rules: Rule[], cameraIds: string[]): string =>
    renderToStaticMarkup(<CameraWatch rules={rules} cameraIds={cameraIds} states={new Map()} blocked={false} onSave={noop} onSwitch={noop} />);
  it("alerts when health stays below 1 for a minute, high priority", () => {
    expect(cameraRuleBody(["c1", "c2"])).toMatchObject({ measure: "camera_health", camera_ids: ["c1", "c2"], compare: "lt", value: 1, for_seconds: 60, severity: "high" });
  });
  it("offers to turn it on when there is no such rule, and stays away with no camera", () => {
    expect(html([], ["c1"])).toContain("role=\"switch\"");
    expect(html([rule], ["c1"])).not.toContain("Delete");
    expect(html([], [])).toBe("");
  });
  it("says when a new camera is not watched yet", () => {
    expect(notCovered(rule, ["c1", "c2"])).toEqual(["c2"]);
    expect(html([rule], ["c1", "c2"])).toContain("Watching 1 of 2 cameras");
    expect(html([rule], ["c1"])).not.toContain("Include all cameras");
  });
});

