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
]);
