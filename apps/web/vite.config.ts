import path from "node:path";
import * as dotenv from "dotenv";
import { reactRouter } from "@react-router/dev/vite";
import { defineConfig } from "vite";
import tsconfigPaths from "vite-tsconfig-paths";

dotenv.config({ path: path.resolve(__dirname, ".env") });

// Expose only vars starting with VITE_
const viteEnv = Object.keys(process.env)
  .filter((k) => k.startsWith("VITE_"))
  .reduce<Record<string, string>>((a, k) => {
    a[k] = process.env[k] ?? "";
    return a;
  }, {});

// postcss, que viene con sanitize-html, pide módulos de node que en el navegador no usa. en desarrollo vite los cambia
// por uno que escribe un aviso en la consola cada vez que se toca; acá van vacíos, como ya quedan en producción.
// solo para lo que pide postcss y solo al juntar las dependencias del navegador
const NODE_ONLY_FOR_POSTCSS = new Set(["fs", "path", "url", "source-map-js"]);
const EMPTY_PREFIX = "\0tn-vacio:";
const emptyNodeModulesForPostcss = {
  name: "tn-modulos-de-node-vacios",
  resolveId(id: string, importer?: string) {
    if (!NODE_ONLY_FOR_POSTCSS.has(id) || !importer?.includes(`${path.sep}postcss${path.sep}`)) return null;
    return EMPTY_PREFIX + id;
  },
  load(id: string) {
    return id.startsWith(EMPTY_PREFIX) ? "export default {};" : null;
  },
};

export default defineConfig(() => ({
  define: {
    "process.env": JSON.stringify(viteEnv),
  },
  build: {
    assetsInlineLimit: 0,
  },
  plugins: [reactRouter(), tsconfigPaths({ projects: [path.resolve(__dirname, "tsconfig.json")] })],
  resolve: {
    alias: {
      // Next.js compatibility shims used within web
      "next/link": path.resolve(__dirname, "app/compat/next/link.tsx"),
      "next/navigation": path.resolve(__dirname, "app/compat/next/navigation.ts"),
      "next/script": path.resolve(__dirname, "app/compat/next/script.tsx"),
    },
    dedupe: ["react", "react-dom"],
  },
  server: {
    host: "127.0.0.1",
  },
  optimizeDeps: {
    rolldownOptions: {
      plugins: [emptyNodeModulesForPostcss],
    },
  },
  // No SSR-specific overrides needed; alias resolves to ESM build
}));
