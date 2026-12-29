import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { defineConfig } from "@playwright/test";

// Własne porty (nie 8080/5173): E2E nie dotyka wspólnie uruchomionych aplikacji.
const BOT_PORT = Number(process.env.E2E_BOT_PORT ?? 18082);
const UI_PORT = Number(process.env.E2E_UI_PORT ?? 15174);
const BOT_URL = `http://127.0.0.1:${BOT_PORT}`;
const UI_URL = `http://127.0.0.1:${UI_PORT}`;

// Wyłącznie syntetyczne dane testowe; bot-core z atrapą wiedzy i stubem klasyfikatora:
// bez sieci do Raggera i OpenRouter, bazy w katalogu tymczasowym (nie data/).
export const E2E_LOGIN = "e2e-admin";
export const E2E_PASSWORD = "e2e-password-123";

// Świeży katalog baz na każde uruchomienie. Konfig ładuje też worker: dziedziczy zmienną
// środowiskową, więc katalog tworzy i usuwa tylko proces główny.
// Usuwamy wyłącznie to, co sami utworzyliśmy.
if (!process.env.SIMPLYBOT_E2E_RUN_DIR) {
  const runDir = mkdtempSync(join(tmpdir(), "simplybot-e2e-"));
  process.env.SIMPLYBOT_E2E_RUN_DIR = runDir;
  process.on("exit", () => rmSync(runDir, { recursive: true, force: true }));
}
const RUN_DIR = process.env.SIMPLYBOT_E2E_RUN_DIR;

export default defineConfig({
  testDir: "./e2e",
  testMatch: "**/*.e2e.ts",
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: UI_URL,
    trace: "retain-on-failure",
    launchOptions: process.env.E2E_CHROMIUM_PATH
      ? { executablePath: process.env.E2E_CHROMIUM_PATH }
      : {},
  },
  webServer: [
    {
      // cwd = ui/: bez .env repozytorium; ustawienia tylko z poniższego env.
      command: `uv run --project .. --package bot-core uvicorn bot_core.main:create_app --factory --host 127.0.0.1 --port ${BOT_PORT}`,
      url: `${BOT_URL}/health`,
      reuseExistingServer: false,
      timeout: 120_000,
      env: {
        BOT_CORE_ENVIRONMENT: "test",
        BOT_CORE_KNOWLEDGE_CLIENT: "fake",
        BOT_CORE_CLASSIFIER_BACKEND: "stub",
        BOT_CORE_ACCOUNTS_DB_PATH: join(RUN_DIR, "accounts.sqlite"),
        BOT_CORE_CONVERSATIONS_DB_PATH: join(RUN_DIR, "conversations.sqlite"),
        BOT_CORE_ADMIN_LOGIN: E2E_LOGIN,
        BOT_CORE_ADMIN_PASSWORD: E2E_PASSWORD,
        BOT_CORE_SENTRY_DSN: "",
      },
    },
    {
      command: `npx vite --port ${UI_PORT}`,
      url: UI_URL,
      reuseExistingServer: false,
      timeout: 60_000,
      env: {
        SIMPLYBOT_DEV_BOT_CORE_URL: BOT_URL,
        // Voice gateway nie działa w E2E: bot-core odpowiada 404 zamiast ECONNREFUSED w logu.
        SIMPLYBOT_DEV_GATEWAY_URL: BOT_URL,
      },
    },
  ],
});
