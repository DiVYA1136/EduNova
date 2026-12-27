import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

// In development, /api is proxied to FastAPI so the browser talks to one origin.
// VITE_PROXY_TARGET changes where the dev server forwards /api (default: the local backend on 8001).
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, ".", "");
  return {
    plugins: [react()],
    server: {
      port: 5173,
      proxy: { "/api": { target: env.VITE_PROXY_TARGET || "http://127.0.0.1:8001", changeOrigin: true } },
    },
  };
});
