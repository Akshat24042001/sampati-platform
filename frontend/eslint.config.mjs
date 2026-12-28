import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";
import noHexColour from "./eslint-rules/no-hex-colour.mjs";

export default defineConfig([
  ...nextVitals,
  ...nextTs,
  globalIgnores([".next/**", "out/**", "next-env.d.ts", "src/lib/api-types.ts"]),
  {
    files: ["src/**/*.{ts,tsx}"],
    plugins: { sampati: { rules: { "no-hex-colour": noHexColour } } },
    rules: { "sampati/no-hex-colour": "error", "@typescript-eslint/no-explicit-any": "error" },
  },
  {
    // Both of these leave text in English after the site's language changes (D61).
    files: ["src/**/*.{ts,tsx}"],
    ignores: ["src/lib/i18n.ts", "src/**/*.test.{ts,tsx}"],
    rules: {
      "no-restricted-imports": ["error", { patterns: [{ group: ["@/lang/*"], message: "Read text with t(), tf() or known()." }] }],
      "no-restricted-syntax": ["error", {
        selector: "CallExpression[callee.name=/^(t|tf|known|dateLocale)$/]:not(:function *)",
        message: "Call this inside a function, so it is read in the chosen language.",
      }],
    },
  },
]);
