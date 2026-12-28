import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The API runs at 127.0.0.1:8765 (`typetrace serve`); /v1 is proxied so the app is same-origin.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { port: 5173, proxy: { "/v1": "http://127.0.0.1:8765" } },
});
