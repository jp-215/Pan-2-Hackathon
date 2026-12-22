import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Dev server proxies API + rendered clips to the application layer.
const BACKEND = process.env.VITE_BACKEND ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/api": BACKEND,
      "/out": BACKEND,
    },
  },
});
