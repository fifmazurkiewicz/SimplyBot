import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const botCore = process.env.VITE_PROXY_BOT_CORE ?? "http://127.0.0.1:8080";
const voiceGateway = process.env.VITE_PROXY_VOICE_GATEWAY ?? "http://127.0.0.1:8002";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "0.0.0.0",
    port: 5173,
    strictPort: true,
    proxy: {
      "/v1/voice": { target: voiceGateway, ws: true, changeOrigin: true },
      "/v1": { target: botCore, changeOrigin: true },
    },
  },
});