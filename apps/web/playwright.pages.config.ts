import { defineConfig } from "@playwright/test";

const live = process.env.GRADGRAPH_PAGES_URL;
const baseURL = live || "http://127.0.0.1:8844/GradGraph/";

export default defineConfig({
  testDir: "pages-tests",
  workers: 1,
  timeout: 180_000,
  expect: { timeout: 60_000 },
  use: { baseURL, actionTimeout: 20_000, trace: "retain-on-failure" },
  webServer: live
    ? undefined
    : {
        command:
          "npx vite preview --host 127.0.0.1 --port 8844 --strictPort --base /GradGraph/ --outDir ../pages/dist",
        url: baseURL,
        reuseExistingServer: false,
      },
});
