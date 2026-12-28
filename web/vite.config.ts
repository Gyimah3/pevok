import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

const server = "http://127.0.0.1:8700";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 3000,
    proxy: {
      "/api": server,
      "/logo": server,
      "/live": { target: server, ws: true },
      "/watch": { target: server, ws: true },
    },
  },
  test: { include: ["src/**/*.test.ts"] },
});
