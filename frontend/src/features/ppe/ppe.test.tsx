import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { HardHat, Footprints, Glasses, Hand, Shirt, Ear, ShieldCheck } from "lucide-react";
import { bodyOfItem, canSave, emptyItem, enabledItems, formOfItem } from "./form";
import { ppeIcon } from "./icons";
import { ItemEditor } from "./item-editor";
import { ItemRow } from "./ppe-screen";
import { gaveUp, TEST_GIVE_UP_MS, type PpeItem, type PpeTest } from "./queries";
import { TestResult } from "./test-panel";

const noop = (): void => undefined;
const HELMET: PpeItem = { id: "h", name: "Helmet", words: "helmet. hard hat.", body_area: "head", enabled: true, preview: true };
const VEST: PpeItem = { ...HELMET, id: "v", name: "Safety vest", words: "safety vest.", body_area: "torso", enabled: false };

describe("item form", () => {
  it("needs a name and a word", () => {
    expect(canSave(emptyItem())).toBe(false);
    expect(canSave({ ...emptyItem(), name: "Helmet", words: "..." })).toBe(false);
    expect(canSave(formOfItem(HELMET))).toBe(true);
    expect(bodyOfItem({ ...formOfItem(HELMET), name: " Helmet " })).toEqual({ name: "Helmet", words: "helmet. hard hat.", body_area: "head", enabled: true });
  });
  it("rules may only name switched on items", () => {
    expect(enabledItems([HELMET, VEST]).map((i) => i.id)).toEqual(["h"]);
  });
});

describe("safety kit screen parts", () => {
  it("shows Preview, the body area and an Off badge", () => {
    const on = renderToStaticMarkup(<ItemRow item={HELMET} busy={false} onEdit={noop} onSwitch={noop} />);
    for (const text of ["Helmet", "Preview", "Head", "Helmet on or off", 'aria-checked="true"']) expect(on).toContain(text);
    const off = renderToStaticMarkup(<ItemRow item={VEST} busy={false} onEdit={noop} onSwitch={noop} />);
    for (const text of ["Off", "Body", "Safety vest on or off", 'aria-checked="false"']) expect(off).toContain(text);
  });
  it("editor has the help icons and area choices", () => {
    const html = renderToStaticMarkup(<ItemEditor form={emptyItem()} saving={false} error={null} onChange={noop} onSave={noop} onCancel={noop} />);
    for (const text of ["Words the model looks for", "Where on the body", "Feet", "Anywhere"]) expect(html).toContain(text);
  });
  it("test result ticks and crosses per numbered person", () => {
    const test = {
      id: "t", camera_id: "c", item_ids: ["h", "v"], status: "done", message: null, has_picture: true,
      created_at: "2026-12-22T10:00:00Z", finished_at: "2026-12-22T10:00:05Z",
      people: [{ number: 1, items: { h: true, v: false } }],
    } as PpeTest;
    const html = renderToStaticMarkup(<TestResult test={test} items={[HELMET, VEST]} />);
    for (const text of ["Person 1", "Helmet", "Wearing", "Safety vest", "Missing"]) expect(html).toContain(text);
    expect(renderToStaticMarkup(<TestResult test={{ ...test, people: [] }} items={[]} />)).toContain("Nobody was found");
  });
});

describe("test timeout", () => {
  it("gives up after a minute, not before", () => {
    expect(gaveUp(null, 1e9)).toBe(false);
    expect(gaveUp(1000, 1000 + TEST_GIVE_UP_MS)).toBe(false);
    expect(gaveUp(1000, 1001 + TEST_GIVE_UP_MS)).toBe(true);
  });
});

describe("item icons", () => {
  it("picks an icon from the name, then the words", () => {
    expect(ppeIcon("Helmet", "")).toBe(HardHat);
    expect(ppeIcon("Hard hat")).toBe(HardHat);
    expect(ppeIcon("Safety goggles")).toBe(Glasses);
    expect(ppeIcon("Gloves")).toBe(Hand);
    expect(ppeIcon("Safety boots")).toBe(Footprints);
    expect(ppeIcon("Hi-vis jacket")).toBe(Shirt);
    expect(ppeIcon("Ear plugs")).toBe(Ear);
    expect(ppeIcon("Thing", "safety vest.")).toBe(Shirt);
    expect(ppeIcon("Thing", "")).toBe(ShieldCheck);
  });
});
