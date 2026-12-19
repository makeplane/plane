/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import fs from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

const i18nRoot = path.resolve(__dirname, "../../../../../../packages/i18n");
const folders = ["locales", "src/locales"];
const locales = fs.readdirSync(path.join(i18nRoot, "locales"));
const read = (folder: string, locale: string, file: string) =>
  JSON.parse(fs.readFileSync(path.join(i18nRoot, folder, locale, file), "utf8")) as Record<string, unknown>;
const get = (obj: unknown, key: string) =>
  key.split(".").reduce<unknown>((acc, part) => (acc as Record<string, unknown> | undefined)?.[part], obj);

describe("the words for Attributes and Features", () => {
  it.each(folders)("are different words in every locale (%s)", (folder) => {
    for (const locale of locales) {
      const features = get(read(folder, locale, "common.json"), "common.features");
      const attributes = get(read(folder, locale, "project-settings.json"), "project_settings.estimates.sidebar_label");
      expect(features, `${locale} features`).toBeTypeOf("string");
      expect(attributes, `${locale} attributes`).toBeTypeOf("string");
      expect(features, `${locale}: Features and Attributes must not share a word`).not.toBe(attributes);
    }
  });

  it.each(folders)("translate the title of the attributes list in every locale (%s)", (folder) => {
    for (const locale of locales) {
      const file = read(folder, locale, "project-settings.json");
      expect(get(file, "project_settings.estimates.list_title"), locale).toBeTypeOf("string");
    }
  });

  it.each(folders)("name the Persian Attributes page with the word the menu uses (%s)", (folder) => {
    const settings = read(folder, "fa", "project-settings.json");
    const attributes = get(settings, "project_settings.estimates.sidebar_label");
    expect(get(settings, "project_settings.estimates.heading")).toBe(attributes);
    // the page body says "attribute", not the old "estimate"
    for (const key of [
      "project_settings.estimates.new",
      "project_settings.estimates.create.label",
      "project_settings.estimates.toasts.created.success.title",
      "project_settings.estimates.switch",
      "project_settings.estimates.current",
      "project_settings.empty_state.estimates.primary_button",
    ]) {
      expect(get(settings, key), key).toContain("ویژگی");
      expect(get(settings, key), key).not.toContain("تخمین");
    }
  });

  it.each(folders)("call a Persian feature a feature, never an attribute (%s)", (folder) => {
    const settings = read(folder, "fa", "project-settings.json");
    expect(get(settings, "project_settings.features.settings.title")).toContain("قابلیت");
    expect(get(settings, "project_settings.features.settings.title")).not.toContain("ویژگی");
    expect(get(read(folder, "fa", "common.json"), "common.features")).toBe("قابلیت‌ها");
  });
});
