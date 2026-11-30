import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Built files are served by Django (WhiteNoise) under /static/, bundles under /static/app/.
// In development Vite serves the app on :5173 and forwards everything else to Django on :8000.
const django = process.env.DJANGO_URL ?? "http://127.0.0.1:8000";

export default defineConfig(({ command }) => ({
  base: command === "build" ? "/static/" : "/",
  plugins: [react(), tailwindcss()],
  build: { outDir: "dist", assetsDir: "app", emptyOutDir: true },
  server: {
    port: 5173,
    proxy: Object.fromEntries(["/api", "/admin", "/static", "/media"].map((p) => [p, { target: django, changeOrigin: false }])),
  },
}));
