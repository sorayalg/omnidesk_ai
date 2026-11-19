import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  base: "./",
  build: {
    outDir: "../apps/accounts/static/accounts/frontend",
    emptyOutDir: true,
    manifest: true,
    rollupOptions: { input: "src/main.jsx" },
  },
});
