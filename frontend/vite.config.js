import { defineConfig } from "vite";
import path from "path";

export default defineConfig({
  base: "./",
  build: {
    outDir: path.resolve(__dirname, "../src/ergon/web"),
    emptyOutDir: true,
    assetsInlineLimit: 100000,
    target: "es2020",
  },
});
