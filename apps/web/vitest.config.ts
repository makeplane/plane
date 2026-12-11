/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { defineConfig } from "vitest/config";

export default defineConfig({
  resolve: {
    tsconfigPaths: true,
    alias: { "next/navigation": new URL("./app/compat/next/navigation.ts", import.meta.url).pathname },
  },
  // Use jsdom storage instead of the Node runtime’s process-level implementation.
  test: { environment: "jsdom", execArgv: ["--no-experimental-webstorage"] },
});
