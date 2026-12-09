import { defineConfig, devices } from "@playwright/test";

const baseURL = "http://127.0.0.1:4173/hospitalscope/";

export default defineConfig({
  testDir: "tests/browser",
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["line"], ["html", { open: "never" }]] : "list",
  use: { ...devices["Desktop Chrome"], baseURL, trace: "retain-on-failure" },
  webServer: {
    command:
      "npm run preview -- --host 127.0.0.1 --port 4173 --strictPort --base /hospitalscope/",
    url: baseURL,
    reuseExistingServer: false,
  },
});
