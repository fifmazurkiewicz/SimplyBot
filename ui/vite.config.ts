import react from "@vitejs/plugin-react";
import { loadEnv } from "vite";
import { defineConfig } from "vitest/config";

const env = loadEnv("development", false, "SIMPLYBOT_DEV_");

// Dev: /v1/voice → voice gateway :8002 (WS); pozostałe /v1 → bot-core :8080.
// Przy przyszłym deployu UI i serwisy muszą być pod tym samym originem albo dostać CORS.
export default defineConfig({
  // .env z korzenia repo (VITE_* trafia do przeglądarki — tylko wartości publiczne, np. ID agenta ElevenLabs).
  envDir: "..",
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    proxy: {
      "/v1/voice": { target: env.SIMPLYBOT_DEV_GATEWAY_URL ?? "http://127.0.0.1:8002", ws: true },
      "/v1": env.SIMPLYBOT_DEV_BOT_CORE_URL ?? "http://127.0.0.1:8080",
    },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    restoreMocks: true,
  },
});
