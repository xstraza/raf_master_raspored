import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// U Docker Compose okruženju bekend je na http://backend:8000.
const apiTarget = process.env.API_PROXY_TARGET ?? "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    port: 5173,
    proxy: {
      "/api": apiTarget,
    },
  },
});
