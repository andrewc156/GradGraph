import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "e2e",
  workers: 1,
  use: { baseURL: "http://127.0.0.1:8842", trace: "retain-on-failure" },
  webServer: {
    command:
      "cd ../.. && uv run --frozen uvicorn apps.api.main:app --port 8842 --no-access-log",
    url: "http://127.0.0.1:8842/openapi.json",
    reuseExistingServer: false,
  },
});
