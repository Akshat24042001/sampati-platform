import path from "node:path";
import { defineConfig } from "vitest/config";

export default defineConfig({
  resolve: { alias: { "@": path.resolve(import.meta.dirname, "src") } },
  test: { testTimeout: 30000, environment: "node", include: ["src/**/*.test.{ts,tsx}", "tests/**/*.test.ts"] },
});
