import { defineConfig } from "tsdown";

export default defineConfig({
  // render-worker is loaded by path as a worker thread, next to start.mjs
  entry: { start: "src/start.ts", "render-worker": "src/lib/pdf/render-worker.ts" },
  outDir: "dist",
  format: ["esm"],
  dts: false,
  clean: true,
  sourcemap: false,
  exports: false,
});
