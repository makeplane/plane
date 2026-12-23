/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import path from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";
import tsconfigPaths from "vite-tsconfig-paths";

const dirname = path.dirname(fileURLToPath(import.meta.url));

export default defineConfig({
  plugins: [tsconfigPaths({ projects: [path.resolve(dirname, "tsconfig.json")] })],
  resolve: {
    alias: {
      // the same Next.js shims the app build uses (vite.config.ts)
      "next/link": path.resolve(dirname, "app/compat/next/link.tsx"),
      "next/navigation": path.resolve(dirname, "app/compat/next/navigation.ts"),
    },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./vitest.setup.ts"],
    include: ["{components,hooks,i18n,lib,providers}/**/*.test.{ts,tsx}"],
    testTimeout: 20000,
  },
});
