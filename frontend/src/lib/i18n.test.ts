import { afterEach, describe, expect, it } from "vitest";
import { dateLocale, serverText, setLanguagePack } from "./i18n";

afterEach(() => setLanguagePack("en"));

describe("server messages and dates", () => {
  it("stays English in English", () => expect(serverText("That zone was not found.")).toBe("That zone was not found."));

  it("translates a fixed message", () => {
    setLanguagePack("hi");
    expect(serverText("That zone was not found.")).toBe("वह ज़ोन नहीं मिला.");
  });

  it("keeps the value inside a message", () => {
    setLanguagePack("gu");
    expect(serverText("Pick at most 92 days.")).toBe("વધુમાં વધુ 92 દિવસ પસંદ કરો.");
  });

  it("leaves a message it does not know", () => {
    setLanguagePack("hi");
    expect(serverText("name: Field required")).toBe("name: Field required");
  });

  it("uses ordinary digits for dates", () => {
    setLanguagePack("mr");
    expect(dateLocale()).toBe("mr-IN-u-nu-latn");
  });
});
