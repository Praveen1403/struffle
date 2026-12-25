import path from "path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const api = "http://127.0.0.1:8765";
const routes = ["/jobs", "/templates", "/schedule", "/uploads", "/files", "/media", "/channels", "/ideas", "/scout", "/candidates", "/settings", "/ai"];

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { "@": path.resolve(__dirname, "./src") },
    // ../remotion/src must use this folder's react/remotion, or hooks break with two copies
    dedupe: ["react", "react-dom", "remotion", "zod"],
  },
  server: {
    fs: { allow: [".."] },
    proxy: Object.fromEntries(routes.map((r) => [r, api])),
  },
});
