import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// React dev server on port 5173 (SRS NFR-SETUP-01).
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, host: true },
  preview: { port: 5173 },
});
