import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// Dev: /v1/voice → voice gateway :8002 (WS); pozostałe /v1 → bot-core :8080.
// Przy przyszłym deployu UI i serwisy muszą być pod tym samym originem albo dostać CORS.
export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    proxy: {
      "/v1/voice": { target: "http://127.0.0.1:8002", ws: true },
      "/v1": "http://127.0.0.1:8080",
    },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    restoreMocks: true,
  },
});
