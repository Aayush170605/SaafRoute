import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// "npm run dev" shows changes at once and sends /api calls to the running services.
export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
  test: { css: true }, // or tests get empty style files, and the test for our colours would see nothing
  build: {
    chunkSizeWarningLimit: 1500, // the map library alone is about 1 MB
    assetsInlineLimit: 0, // fonts stay files of their own, because the gateway's rules for the page refuse them inside the CSS
  },
});
