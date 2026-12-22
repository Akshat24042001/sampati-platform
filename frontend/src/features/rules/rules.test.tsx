import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { valueText } from "./changes";
import { ChangeList } from "./change-list";
import { RuleBuilder } from "./rule-builder";
import { applyTemplate, bodyOf, durationText, emptyForm, formOf, problem, sentence, type Rule } from "./sentence";
import { typeLimits, zoneType, newDraft } from "@/features/zones/editor";

const noop = (): void => undefined;
const ZONES = [{ id: "z1", name: "Store" }];

describe("templates", () => {
  it("restricted area alerts at once when anyone is inside", () => {
    const form = applyTemplate(emptyForm("z1"), "restricted", "Store");
    expect(form).toMatchObject({ compare: "gt", value: "0", duration: "0", unit: "min", severity: "high", zoneId: "z1" });
    expect(form.name).toBe("Nobody allowed in Store");
    expect(sentence(form, "Store")).toBe("When people in Store are more than 0 at once, alert with high priority");
  });
  it("post must be staffed waits 3 minutes with fewer than 1", () => {
    const body = bodyOf(applyTemplate(emptyForm("z1"), "staffed", "Store"), "Store");
    expect(body).toMatchObject({ measure: "people_in_zone", zone_ids: ["z1"], compare: "lt", value: 1, for_seconds: 180 });
  });
  it("too many people is more than 5", () => {
    expect(applyTemplate(emptyForm("z1"), "crowded", "Store")).toMatchObject({ compare: "gt", value: "5" });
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
      rule_key: "r1", name: "Boiler", measure: "people_in_zone", zone_ids: ["z1"], camera_ids: [],
      compare: "lt", value: 1, for_seconds: 180, severity: "medium", cooldown_seconds: 60,
    };
    expect(formOf(rule)).toMatchObject({ id: "r1", duration: "3", unit: "min", value: "1", cooldown: 60 });
    expect(formOf({ ...rule, for_seconds: 30 })).toMatchObject({ duration: "30", unit: "s" });
    expect(bodyOf(formOf(rule), "Store").cooldown_seconds).toBe(60);
  });
  it("shows the dropdowns and the three templates", () => {
    const html = renderToStaticMarkup(
      <RuleBuilder form={emptyForm("z1")} zones={ZONES} saving={false} error={null} onChange={noop} onSave={noop} onDelete={noop} onCancel={noop} />,
    );
    for (const text of ["Restricted area", "Post must be staffed", "Too many people", "fewer than", "Store"]) {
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
  it("zone types set the limits, and a new zone is normal", () => {
    expect(typeLimits("restricted")).toEqual({ minPeople: "0", maxPeople: "0" });
    expect(zoneType(newDraft())).toBe("normal");
    expect(zoneType({ ...newDraft(), minPeople: "2" })).toBeNull();
  });
});

describe("safety kit rule", () => {
  const KIT = [{ id: "h", name: "Helmet" }, { id: "v", name: "Safety vest" }];
  it("template is more than 0 for 10 seconds, high, and needs an item", () => {
    const form = applyTemplate(emptyForm("z1"), "ppe", "Line 2");
    expect(form).toMatchObject({ measure: "people_missing_ppe", compare: "gt", value: "0", duration: "10", unit: "s", severity: "high" });
    expect(problem(form)).toBe("rules.needItems");
    const body = bodyOf({ ...form, items: ["h"] }, "Line 2");
    expect(body).toMatchObject({ measure: "people_missing_ppe", items: ["h"], for_seconds: 10 });
    expect(bodyOf({ ...emptyForm("z1"), items: ["h"] }, "Store").items).toEqual([]);
  });
  it("shows the item choices only for the safety kit measure", () => {
    const form = { ...applyTemplate(emptyForm("z1"), "ppe", "Store"), items: ["v"] };
    const html = renderToStaticMarkup(
      <RuleBuilder form={form} zones={ZONES} kitItems={KIT} saving={false} error={null} onChange={noop} onSave={noop} onDelete={noop} onCancel={noop} />,
    );
    for (const text of ["people without safety kit in", "Helmet", "Safety vest", "Safety kit items"]) expect(html).toContain(text);
    const plain = renderToStaticMarkup(
      <RuleBuilder form={emptyForm("z1")} zones={ZONES} kitItems={KIT} saving={false} error={null} onChange={noop} onSave={noop} onDelete={noop} onCancel={noop} />,
    );
    expect(plain).not.toContain("Safety kit items");
  });
  it("reads saved items back", () => {
    const rule: Rule = {
      rule_key: "r2", name: "Helmets", measure: "people_missing_ppe", zone_ids: ["z1"], camera_ids: [], items: ["h"],
      compare: "gt", value: 0, for_seconds: 10, severity: "high", cooldown_seconds: 600,
    };
    expect(formOf(rule)).toMatchObject({ measure: "people_missing_ppe", items: ["h"] });
  });
});
