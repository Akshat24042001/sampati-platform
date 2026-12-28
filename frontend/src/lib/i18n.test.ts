import { afterEach, describe, expect, it } from "vitest";
import { sentence, type Entry } from "@/features/changes/logic";
import { choiceLabel } from "@/features/settings/logic";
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

describe("text looked up by a server value", () => {
  const entry = { action: "auth.session_create", actor_label: "asha", entity_type: "session", old_value: null, new_value: null } as Entry;

  it("follows the language", () => {
    expect(choiceLabel("camera.detection_stream", "sub")).toBe("Small stream (faster)");
    setLanguagePack("hi");
    expect(choiceLabel("camera.detection_stream", "sub")).toBe("छोटी स्ट्रीम (तेज़)");
    expect(sentence(entry)).toBe("asha ने साइन इन नया किया");
  });

  it("reads in English when the language has no such line", () => {
    setLanguagePack("ta");
    expect(sentence(entry)).toBe("asha renewed a sign in");
  });
});
