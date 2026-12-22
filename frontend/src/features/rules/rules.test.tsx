import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { valueText } from "./changes";
import { ChangeList } from "./draft-bar";
import { RuleBuilder } from "./rule-builder";
import { applyTemplate, bodyOf, emptyForm, formOf, problem, sentence, type Rule } from "./sentence";
import { typeLimits, zoneType, newDraft } from "@/features/zones/editor";

const noop = (): void => undefined;
const ZONES = [{ id: "z1", name: "Store" }];

describe("templates", () => {
  it("restricted area alerts at once when anyone is inside", () => {
    const form = applyTemplate(emptyForm("z1"), "restricted", "Store");
    expect(form).toMatchObject({ compare: "gt", value: "0", minutes: "0", severity: "high", zoneId: "z1" });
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

describe("sentence builder", () => {
  it("blocks saving without a zone or with bad numbers", () => {
    expect(problem(emptyForm(""))).toBe("rules.needZone");
    expect(problem({ ...emptyForm("z1"), value: "1.5" })).toBe("rules.badValue");
    expect(problem({ ...emptyForm("z1"), minutes: "-1" })).toBe("rules.badMinutes");
    expect(problem(emptyForm("z1"))).toBeNull();
  });
  it("names an unnamed rule with its sentence and keeps seconds as minutes", () => {
    const body = bodyOf({ ...emptyForm("z1"), minutes: "1.5" }, "Store");
    expect(body.for_seconds).toBe(90);
    expect(body.name).toBe("When people in Store are fewer than 1 for 1.5 min, alert with high priority");
  });
  it("reads a saved rule back into the sentence", () => {
    const rule: Rule = {
      rule_key: "r1", name: "Boiler", measure: "people_in_zone", zone_ids: ["z1"], camera_ids: [],
      compare: "lt", value: 1, for_seconds: 180, severity: "medium", cooldown_seconds: 60,
    };
    expect(formOf(rule)).toMatchObject({ id: "r1", minutes: "3", value: "1", cooldown: 60 });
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
