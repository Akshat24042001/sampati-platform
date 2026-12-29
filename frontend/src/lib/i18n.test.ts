import { afterEach, describe, expect, it } from "vitest";
import { sentence, type Entry } from "@/features/changes/logic";
import { choiceLabel } from "@/features/settings/logic";
import { LANGUAGES, formatWhen, serverText, setLanguagePack } from "./i18n";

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

  it("writes dates in the language, also where the browser has no names for it", () => {
    const when = new Date("2026-12-28T00:00:00Z");
    const day = { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" } as const;
    const shown = (["en", "mr", "or", "as", "pa"] as const).map((code) => {
      setLanguagePack(code);
      return formatWhen(when, day);
    });
    expect(shown[0]).toBe("Mon 28 Dec");
    for (const text of shown.slice(1)) expect(text).toMatch(/^[^A-Za-z]+ 28 [^A-Za-z]+$/);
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
    expect(sentence(entry)).not.toContain("renewed");
    // Every language is complete now, so take one line out to see the fallback.
    const lines: Partial<Record<string, string>> | undefined = LANGUAGES.find((l) => l.code === "ta")?.pack.changes.action.auth;
    const own = lines?.session_create;
    if (!lines || !own) throw new Error("the Tamil line is missing");
    delete lines.session_create;
    expect(sentence(entry)).toBe("asha renewed a sign in");
    lines.session_create = own;
  });
});
