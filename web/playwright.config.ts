import { defineConfig, devices } from "@playwright/test";

const url = process.env.PEVOK_TEST_DATABASE_URL;
if (!url) throw new Error("These tests need a database. Run them with: make e2e");

const PORT = process.env.PEVOK_TEST_PORT ?? "8711";
export const SERVER = `http://127.0.0.1:${PORT}`;
export const SERVER_ENV = {
  PEVOK_DATABASE_URL: url,
  PEVOK_SECRET_KEY: "only-for-tests-only-for-tests-only",
  PEVOK_PRACTICE: "true",
};
const chrome = process.env.CI ? {} : { channel: "chrome" };

export default defineConfig({
  testDir: "e2e",
  fullyParallel: true,
  workers: 4,
  forbidOnly: !!process.env.CI,
  use: { baseURL: SERVER, ...chrome },
  projects: [
    { name: "desktop", use: { viewport: { width: 1280, height: 800 } } },
    { name: "phone", use: { ...devices["Pixel 7"], ...chrome } },
  ],
  webServer: {
    command: `uv run pevok serve --port ${PORT}`,
    cwd: "..",
    env: SERVER_ENV,
    url: `${SERVER}/health/ready`,
  },
});
