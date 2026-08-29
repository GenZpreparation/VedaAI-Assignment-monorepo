import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    open: true,
    proxy: {
      // Forward API calls to the FastAPI backend during local dev so the
      // frontend can just use relative "/api/..." URLs (see src/api.js).
      // Override the target with VITE_BACKEND_URL if the backend runs
      // somewhere other than http://localhost:8000.
      "/api": {
        target: process.env.VITE_BACKEND_URL || "http://localhost:8000",
        changeOrigin: true,
      },
    },
  },
});
