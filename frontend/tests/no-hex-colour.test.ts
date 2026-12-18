import { ESLint } from "eslint";
import { describe, expect, it } from "vitest";

async function lint(code: string): Promise<string[]> {
  const eslint = new ESLint({ cwd: process.cwd() });
  const [res] = await eslint.lintText(code, { filePath: "src/components/sample.tsx" });
  return res.messages.filter((m) => m.ruleId === "sampati/no-hex-colour").map((m) => m.message);
}

describe("no-hex-colour rule", () => {
  it("fails on a short hex colour", async () => {
    const out = await lint('export const a = <div className="text-[#fff]" />;\n');
    expect(out).toHaveLength(1);
  });

  it("fails on a long hex colour in a style value", async () => {
    const out = await lint('export const s = { color: "#1F3D2E" };\n');
    expect(out).toHaveLength(1);
  });

  it("passes when only theme tokens are used", async () => {
    const out = await lint('export const a = <div className="bg-forest text-white" />;\n');
    expect(out).toHaveLength(0);
  });
});
