import os from "node:os";
import path from "node:path";

import { defineConfig, devices } from "@playwright/test";

// Isolated database and uploads per run: e2e never touches data/private.
const tmp = path.join(os.tmpdir(), `quorum-e2e-${process.pid}`);
const PORT = 8765;

export default defineConfig({
  testDir: "./e2e",
  timeout: 90_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  reporter: [["list"]],
  use: { baseURL: `http://127.0.0.1:${PORT}`, trace: "retain-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: `npm run build && cd ../backend && python -m uv run uvicorn --factory quorum.api.main:create_app --port ${PORT}`,
    url: `http://127.0.0.1:${PORT}/api/health`,
    timeout: 240_000,
    reuseExistingServer: false,
    env: {
      QUORUM_DATABASE_URL: `sqlite:///${path.join(tmp, "e2e.sqlite").replaceAll("\\", "/")}`,
      QUORUM_UPLOADS_DIR: path.join(tmp, "uploads"),
      // Offline candles (real public BTC data saved in the backend's test fixtures)
      QUORUM_SIM_BARS_CSV: ["BTCUSDT-15m-futures-2024-03-11_16.csv", "BTCUSDT-1m-futures-2024-03-11_15.csv"]
        .map((f) => path.resolve(import.meta.dirname, "../backend/tests/fixtures/market", f))
        .join(path.delimiter),
    },
  },
});
