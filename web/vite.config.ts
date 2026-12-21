import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// "npm run dev" shows changes at once and sends /api calls to the running services.
export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
  build: { chunkSizeWarningLimit: 1500 }, // the map library alone is about 1 MB
});
