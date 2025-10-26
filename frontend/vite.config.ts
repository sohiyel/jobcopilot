import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath } from "url";
import { dirname, resolve } from "path";

const __filename = fileURLToPath(import.meta.url);
const __dirname = dirname(__filename);

export default defineConfig({
  plugins: [react()],
  envDir: resolve(__dirname, ".."),
  server: {
    port: 5173,
    open: true,
  },
  preview: {
    port: 4173,
  },
});
