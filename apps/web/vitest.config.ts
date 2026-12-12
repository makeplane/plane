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
  // Same compat shims as vite.config.ts, so modules that import next/* resolve under test.
  resolve: {
    alias: {
      "next/link": path.resolve(dirname, "app/compat/next/link.tsx"),
      "next/navigation": path.resolve(dirname, "app/compat/next/navigation.ts"),
    },
  },
  test: {
    // Component tests need a DOM but not a real browser, so `pnpm test` runs without browsers.
    environment: "jsdom",
    include: [
      "components/**/*.test.{ts,tsx}",
      "helpers/**/*.test.{ts,tsx}",
      "hooks/**/*.test.{ts,tsx}",
      "store/**/*.test.{ts,tsx}",
    ],
    setupFiles: ["./vitest.setup.ts"],
    // The i18n catalog and the select popups load lazily, which is slow on a cold run.
    testTimeout: 20000,
  },
});
