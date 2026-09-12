import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  build: { outDir: "dist", sourcemap: false, chunkSizeWarningLimit: 700 },
  server: {
    port: 5173,
    // Dev server talks to the API directly so the app uses same-origin /api
    // paths in both dev and production.
    proxy: { "/api": { target: "http://localhost:8000", changeOrigin: true } },
  },
});
