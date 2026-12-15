import path from "node:path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const backend = process.env.DEPENDENX_API ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": path.resolve(__dirname, "src") } },
  server: { port: 5173, proxy: { "/api": { target: backend, changeOrigin: true } } },
  preview: { port: 4173, proxy: { "/api": { target: backend, changeOrigin: true } } },
  build: { chunkSizeWarningLimit: 1200 },
});
