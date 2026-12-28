import { defineConfig, devices } from "@playwright/test";

// End-to-end run against the real web app and the real FastAPI app with offline adapters
// (OFFLINE_MODE=1): no Agora, Claude or Azure keys needed, so it runs in CI.
const API_PORT = 8010;
const WEB_PORT = 3100;

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  fullyParallel: false,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["github"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: `http://localhost:${WEB_PORT}`,
    trace: "retain-on-failure",
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] }, testIgnore: /responsive\.spec\.ts/ },
    { name: "mobile", use: { ...devices["Pixel 7"] }, testMatch: /(responsive|screens)\.spec\.ts/ },
  ],
  webServer: [
    {
      command: `uv run --directory ../backend uvicorn classact.main:app --port ${API_PORT}`,
      url: `http://localhost:${API_PORT}/healthz`,
      env: {
        OFFLINE_MODE: "1",
        CORS_ORIGINS: `http://localhost:${WEB_PORT}`,
        SUPABASE_URL: "",
        SUPABASE_JWT_SECRET: "",
      },
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
    },
    {
      command: `pnpm exec next dev --port ${WEB_PORT}`,
      url: `http://localhost:${WEB_PORT}`,
      env: {
        NEXT_DIST_DIR: ".next-e2e",
        NEXT_PUBLIC_API_URL: `http://localhost:${API_PORT}`,
        NEXT_PUBLIC_SUPABASE_URL: "",
        NEXT_PUBLIC_SUPABASE_ANON_KEY: "",
      },
      reuseExistingServer: !process.env.CI,
      timeout: 180_000,
    },
  ],
});
