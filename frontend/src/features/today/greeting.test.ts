import { describe, expect, it } from "vitest";
import { greetingLine } from "./greeting";

describe("personal greeting", () => {
  it("changes with the time of day and uses the name", () => {
    expect(greetingLine("akshat", 9)).toMatch(/^Good morning, Akshat\./);
    expect(greetingLine("akshat", 14)).toMatch(/^Good afternoon, Akshat\./);
    expect(greetingLine("akshat", 19)).toMatch(/^Good evening, Akshat\./);
  });
  it("falls back to the plain line without a user", () => {
    expect(greetingLine(undefined, 9)).toBe("What needs you, and how every zone is doing.");
  });
});
