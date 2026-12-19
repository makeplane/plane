/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import fs from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { EUserProjectRoles } from "@plane/types";
import { GROUPED_PROJECT_SETTINGS, PROJECT_SETTINGS, PROJECT_SETTINGS_CATEGORY } from "@plane/constants";
import { PROJECT_FEATURE_TOGGLES } from "./feature-toggles";

const i18nRoot = path.resolve(__dirname, "../../../../../../packages/i18n");
const readSettings = (folder: string, locale: string) =>
  JSON.parse(fs.readFileSync(path.join(i18nRoot, folder, locale, "project-settings.json"), "utf8")) as Record<
    string,
    unknown
  >;
const get = (obj: unknown, key: string) =>
  key.split(".").reduce<unknown>((acc, part) => (acc as Record<string, unknown> | undefined)?.[part], obj);

describe("project Feature Settings page", () => {
  it("lists exactly the five feature switches (modules lives on its own page), each writing a different project field", () => {
    expect(PROJECT_FEATURE_TOGGLES.map((f) => f.property)).toEqual([
      "cycle_view",
      "issue_views_view",
      "page_view",
      "inbox_view",
      "mindmap_view",
    ]);
    expect(PROJECT_FEATURE_TOGGLES.map((f) => f.property)).not.toContain("module_view");
  });

  it.each(["locales", "src/locales"])("has a title and description in en and fa (%s)", (folder) => {
    for (const locale of ["en", "fa"]) {
      const file = readSettings(folder, locale);
      for (const feature of PROJECT_FEATURE_TOGGLES) {
        expect(get(file, feature.titleKey), `${locale} ${feature.titleKey}`).toBeTypeOf("string");
        expect(get(file, feature.descriptionKey), `${locale} ${feature.descriptionKey}`).toBeTypeOf("string");
      }
      for (const key of ["title", "short_title", "description"]) {
        expect(get(file, `project_settings.features.settings.${key}`), `${locale} settings.${key}`).toBeTypeOf(
          "string"
        );
      }
    }
  });

  it("keeps the two locale folders identical", () => {
    for (const locale of ["en", "fa"]) {
      expect(readSettings("locales", locale)).toEqual(readSettings("src/locales", locale));
    }
  });

  it("drops the strings of the removed cycles / views / pages / intake pages", () => {
    const en = readSettings("locales", "en");
    for (const feature of ["cycles", "views", "pages", "intake"]) {
      for (const key of ["title", "short_title", "description"]) {
        expect(get(en, `project_settings.features.${feature}.${key}`)).toBeUndefined();
      }
    }
  });
});

describe("project settings navigation", () => {
  it("shows Feature Settings first under Features, admin only", () => {
    const features = GROUPED_PROJECT_SETTINGS[PROJECT_SETTINGS_CATEGORY.FEATURES];
    expect(features[0]).toBe(PROJECT_SETTINGS.features_settings);
    expect(PROJECT_SETTINGS.features_settings.href).toBe("/features/settings");
    expect(PROJECT_SETTINGS.features_settings.access).toEqual([EUserProjectRoles.ADMIN]);
    expect(
      PROJECT_SETTINGS.features_settings.highlight(
        "/w/settings/projects/p/features/settings/",
        "/w/settings/projects/p"
      )
    ).toBe(true);
  });

  it.each(["locales", "src/locales"])("translates every sidebar label under Features in en and fa (%s)", (folder) => {
    const features = GROUPED_PROJECT_SETTINGS[PROJECT_SETTINGS_CATEGORY.FEATURES];
    for (const locale of ["en", "fa"]) {
      const files = ["common", "project-settings"].map(
        (name) =>
          JSON.parse(fs.readFileSync(path.join(i18nRoot, folder, locale, `${name}.json`), "utf8")) as Record<
            string,
            unknown
          >
      );
      for (const item of features) {
        const found = files.some((file) => typeof get(file, item.i18n_label) === "string");
        expect(found, `${locale} ${item.i18n_label}`).toBe(true);
      }
    }
  });

  it("no longer has separate pages for cycles, views, pages and intake", () => {
    const keys = Object.keys(PROJECT_SETTINGS);
    for (const gone of ["features_cycles", "features_views", "features_pages", "features_intake"]) {
      expect(keys).not.toContain(gone);
    }
    const hrefs = GROUPED_PROJECT_SETTINGS[PROJECT_SETTINGS_CATEGORY.FEATURES].map((i) => i.href);
    expect(hrefs).toEqual(["/features/settings", "/features/modules", "/features/time-tracking"]);
  });
});

describe("time tracking settings page", () => {
  const pageFile = path.resolve(
    __dirname,
    "../../../../app/(all)/[workspaceSlug]/(settings)/settings/projects/[projectId]/features/time-tracking/page.tsx"
  );
  const source = fs.readFileSync(pageFile, "utf8");

  it("has no hardcoded Persian text, so it follows the selected language", () => {
    expect(source).not.toMatch(/[\u0600-\u06FF]/);
    expect(source).not.toContain('dir="rtl"');
  });

  it.each(["locales", "src/locales"])("has every key it uses in en and fa (%s)", (folder) => {
    const keys = [...source.matchAll(/"(project_settings\.features\.time_tracking\.[a-z_.]+)"/g)].map((m) => m[1]);
    expect(keys.length).toBeGreaterThan(20);
    for (const locale of ["en", "fa"]) {
      const file = readSettings(folder, locale);
      for (const key of new Set(keys)) expect(get(file, key), `${locale} ${key}`).toBeTypeOf("string");
    }
  });
});
