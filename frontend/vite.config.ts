/// <reference types="vitest/config" />
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

// Geliştirmede tarayıcı yalnızca Vite'a konuşur; /api istekleri FastAPI'ye aktarılır.
// Böylece backend'e CORS eklemek gerekmez ve token yalnızca Authorization başlığında taşınır.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const target = env.FINCOMPLAINT_API_URL || "http://127.0.0.1:8000";
  const proxy = {
    "/api": { target, changeOrigin: true, rewrite: (p: string) => p.replace(/^\/api/, "") },
  };
  return {
    plugins: [react(), tailwindcss()],
    server: { host: "127.0.0.1", port: 5173, proxy },
    preview: { host: "127.0.0.1", port: 4173, proxy },
    build: {
      sourcemap: false,
      rollupOptions: {
        output: {
          manualChunks: {
            react: ["react", "react-dom", "react-router-dom", "@tanstack/react-query"],
            charts: ["recharts"],
          },
        },
      },
    },
    test: {
      environment: "jsdom",
      globals: true,
      setupFiles: ["./src/test/setup.ts"],
      css: false,
      restoreMocks: true,
      // jsdom/undici göreli URL çözemez; testlerde API tam adresle çağrılır (MSW yakalar)
      env: { VITE_API_BASE: "http://localhost/api" },
    },
  };
});
