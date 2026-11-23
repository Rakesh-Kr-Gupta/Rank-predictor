import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";

export default defineConfig(({ isSsrBuild }) => ({
  plugins: [react()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  server: { port: 5173, proxy: { "/api": "http://localhost:8000" } },
  preview: { port: 4173, proxy: { "/api": "http://localhost:8000" } },
  build: {
    sourcemap: false,
    target: "es2020",
    rollupOptions: isSsrBuild ? {} : {
      output: { manualChunks: { vendor: ["react", "react-dom", "react-router-dom"], query: ["@tanstack/react-query"] } },
    },
  },
  ssr: { noExternal: ["react-helmet-async"] },
  test: { environment: "jsdom", globals: true, setupFiles: ["./src/test/setup.ts"], include: ["src/**/*.test.tsx", "src/**/*.test.ts"] },
}) as never);
