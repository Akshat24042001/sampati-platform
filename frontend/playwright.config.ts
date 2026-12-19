import path from "node:path";
import { defineConfig } from "@playwright/test";

const ROOT = path.resolve(import.meta.dirname, "..");
const PORT = 8765;
const SETUP_TIMEOUT_MS = 240_000;
const python = path.join(ROOT, ".venv", "Scripts", "python");

// One origin (D29): setup makes the e2e database and plays the clip, then uvicorn serves API and built UI.
export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  reporter: [["list"]],
  outputDir: "./test-results",
  use: { baseURL: `http://127.0.0.1:${PORT}`, browserName: "chromium" },
  webServer: {
    command: `"${python}" -m tools.e2e_setup && "${python}" -m uvicorn backend.app.main:app --host 127.0.0.1 --port ${PORT} --no-access-log`,
    cwd: ROOT,
    url: `http://127.0.0.1:${PORT}/api/v1/health`,
    reuseExistingServer: false,
    timeout: SETUP_TIMEOUT_MS,
    env: { SAMPATI_SERVE_UI: "1", SAMPATI_DB_NAME: "sampati_e2e" },
  },
});
