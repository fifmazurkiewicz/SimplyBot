import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// Dev: /v1 trafia do bot-core na tym samym originie (bez CORS w S0).
// Przy przyszłym deployu UI i bot-core muszą być pod tym samym originem albo dostać CORS.
export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    proxy: { "/v1": "http://127.0.0.1:8080" },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    restoreMocks: true,
  },
});
