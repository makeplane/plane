/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import fs from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

const i18nRoot = path.resolve(__dirname, "../../../../packages/i18n");
const folders = ["locales", "src/locales"];
const locales = fs.readdirSync(path.join(i18nRoot, "locales"));
const read = (folder: string, locale: string, file: string) =>
  JSON.parse(fs.readFileSync(path.join(i18nRoot, folder, locale, file), "utf8")) as Record<string, unknown>;
const get = (obj: unknown, key: string) =>
  key.split(".").reduce<unknown>((acc, part) => (acc as Record<string, unknown> | undefined)?.[part], obj);

// the words on the main menu rail and its context menu
const NAVIGATION_KEYS = [
  "sidebar.home",
  "sidebar.work_spaces",
  "sidebar.teams",
  "sidebar.projects",
  "sidebar.settings",
  "sidebar.icon_only",
  "sidebar.icon_with_label",
  "sidebar.dock_rail",
  "sidebar.undock_rail",
];

describe("main menu labels", () => {
  it.each(folders)("are translated in every locale (%s)", (folder) => {
    expect(locales.length).toBeGreaterThanOrEqual(24);
    for (const locale of locales) {
      const file = read(folder, locale, "navigation.json");
      for (const key of NAVIGATION_KEYS) {
        expect(get(file, key), `${locale} ${key}`).toBeTypeOf("string");
      }
    }
  });

  it("differ from English where a language has its own words", () => {
    for (const locale of ["fa", "ar", "ja", "ru"]) {
      const file = read("locales", locale, "navigation.json");
      expect(get(file, "sidebar.work_spaces"), locale).not.toBe("Work Spaces");
      expect(get(file, "sidebar.teams"), locale).not.toBe("Teams");
    }
  });
});
