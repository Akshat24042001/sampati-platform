import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { RuleBuilder } from "./rule-builder";
import { applyTemplate, bodyOf, emptyForm, formOf, type Rule, type RuleForm } from "./sentence";
import { ANY_RULE, applyUseCase, changeZone, locksOf, mustPick, type RuleChoices, type UseCase } from "./use-case";

const noop = (): void => undefined;
const COUNTER: UseCase = {
  id: "u1", name: "Counter empty", help: "Nobody is at the counter.", measure: "people_in_zone", compare: "lt", value: 1, value_open: false,
  for_seconds: 180, severity: "medium", window: null, permit: "any", cameras: 2, cameras_used: 1,
};
const QUEUE: UseCase = { ...COUNTER, id: "u2", name: "Queue", compare: "gt", value: 5, value_open: true, cameras: null };
const SOLD: RuleChoices = { only_these: true, use_cases: [COUNTER, QUEUE] };
const show = (form: RuleForm, choices: RuleChoices, saved: RuleForm | null = null): string =>
  renderToStaticMarkup(<RuleBuilder form={form} zones={[{ id: "z1", name: "Till" }]} choices={choices} saved={saved} saving={false} error={null} onChange={noop} onSave={noop} onDelete={noop} onCancel={noop} />);

describe("a client's rule", () => {
  it("starts with picking a use case and shows nothing else", () => {
    const form = emptyForm("z1");
    expect(mustPick(form, SOLD)).toBe(true);
    const html = show(form, SOLD);
    expect(html).toContain("Counter empty");
    expect(html).toContain("On 1 of 2 cameras");
    expect(html).not.toContain("Nobody allowed");
    expect(html).not.toContain("Save");
  });
  it("is filled by the use case and keeps its id", () => {
    const form = applyUseCase(emptyForm("z1"), COUNTER, "Till");
    expect(bodyOf(form, "Till")).toMatchObject({ name: "Counter empty: Till", use_case_id: "u1", compare: "lt", value: 1, for_seconds: 180 });
    expect(locksOf(form, null, SOLD)).toEqual({ meaning: true, value: true });
    expect(locksOf(applyUseCase(form, QUEUE, ""), null, SOLD)).toEqual({ meaning: true, value: false });
    expect(show(form, SOLD)).not.toContain('aria-label="What to watch"');
  });
  it("the made name follows the zone, a typed name stays", () => {
    const zones = [{ id: "z1", name: "Till" }, { id: "z2", name: "Bar" }];
    const form = applyUseCase(emptyForm("z1"), COUNTER, "Till");
    expect(changeZone(form, "z2", zones, SOLD)).toEqual({ zoneId: "z2", name: "Counter empty: Bar" });
    expect(changeZone({ ...form, name: "Mine" }, "z2", zones, SOLD)).toEqual({ zoneId: "z2" });
  });
  it("keeps the id when an existing rule is opened and saved", () => {
    const rule = { ...bodyOf(applyUseCase(emptyForm("z1"), COUNTER, "Till"), "Till"), rule_key: "r1" } as unknown as Rule;
    expect(bodyOf(formOf(rule), "Till").use_case_id).toBe("u1");
  });
  it("a rule from before keeps its meaning, and its number only above 1", () => {
    const old = { ...emptyForm("z1"), id: "r1" };
    expect(locksOf(old, old, SOLD)).toEqual({ meaning: true, value: true });
    const crowd = { ...old, compare: "gt" as const, value: "8" };
    expect(locksOf({ ...crowd, value: "" }, crowd, SOLD)).toEqual({ meaning: true, value: false });
  });
});

it("without use cases the builder is as before, and a template drops the use case", () => {
  expect(mustPick(emptyForm("z1"), ANY_RULE)).toBe(false);
  expect(show(emptyForm("z1"), ANY_RULE)).toContain("Nobody allowed");
  expect(applyTemplate(applyUseCase(emptyForm("z1"), COUNTER, ""), "restricted", "").useCase).toBeNull();
});

it("Aivaura gets both: the use cases and any rule", () => {
  const html = show(emptyForm("z1"), { ...SOLD, only_these: false });
  expect(html).toContain("Counter empty");
  expect(html).toContain("Nobody allowed");
});
