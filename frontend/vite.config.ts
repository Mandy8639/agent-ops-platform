import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Default build: dist/ with absolute asset paths, served by FastAPI.
// `--mode pages`: docs/ with relative asset paths ("./"), served by
// GitHub Pages from the repo — the tune-and-serve house pattern. The
// Pages build has no live API; api.ts falls back to the bundled
// snapshot.json for reads.
export default defineConfig(({ mode }) => ({
  base: mode === "pages" ? "./" : "/",
  plugins: [react()],
  build:
    mode === "pages"
      ? { outDir: "../docs", emptyOutDir: true }
      : { outDir: "dist", emptyOutDir: true },
  server: {
    // `npm run dev` proxies API calls to the FastAPI backend.
    proxy: { "/api": "http://localhost:8000" },
  },
}));
