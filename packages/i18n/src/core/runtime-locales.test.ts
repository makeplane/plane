/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// The built package loads `../locales`, while the tooling (types, sync check) reads `src/locales`.
// A key added to only one of them type-checks and still shows as a raw key on screen.

import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

const read = (root: string, language: string) =>
  JSON.parse(readFileSync(path.resolve(import.meta.dirname, root, language, "auth.json"), "utf8"));

describe("runtime locales", () => {
  it.each(["en", "fa"])("%s sign-up and onboarding strings match the source files", (language) => {
    const source = read("../locales", language);
    const runtime = read("../../locales", language);

    expect(runtime.auth_flow).toEqual(source.auth_flow);
    expect(runtime.onboarding).toEqual(source.onboarding);
  });
});
