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
const read = (folder: string, locale: string) =>
  JSON.parse(fs.readFileSync(path.join(i18nRoot, folder, locale, "home.json"), "utf8")) as {
    home: { greeting?: Record<string, string> };
  };

describe("the Home greeting", () => {
  it.each(folders)("is a whole sentence per time of day in every locale (%s)", (folder) => {
    for (const locale of locales) {
      const greeting = read(folder, locale).home.greeting;
      for (const part of ["morning", "afternoon", "evening"]) {
        // one sentence with the name in it: a word for "good" glued to a word for "afternoon" is
        // wrong in most languages
        expect(greeting?.[part], `${locale} ${part}`).toContain("{name}");
      }
      expect(greeting?.morning, `${locale}: three different greetings or fewer`).toBeTypeOf("string");
    }
  });

  it("reads naturally in Persian", () => {
    const greeting = read("locales", "fa").home.greeting!;
    expect(greeting.morning).toBe("صبح بخیر، {name}");
    expect(greeting.afternoon).toBe("بعدازظهر بخیر، {name}");
    expect(greeting.evening).toBe("عصر بخیر، {name}");
    for (const sentence of Object.values(greeting)) expect(sentence).not.toContain("خوب");
  });

  it("is in the words of each language, not English, for the languages with their own", () => {
    for (const locale of ["fa", "ar", "de", "ru", "ja", "zh-CN"]) {
      expect(read("locales", locale).home.greeting?.morning, locale).not.toBe("Good morning, {name}");
    }
  });

  it.each(folders)("names the My work tab in every locale (%s)", (folder) => {
    for (const locale of locales) {
      const file = JSON.parse(fs.readFileSync(path.join(i18nRoot, folder, locale, "home.json"), "utf8")) as {
        home: { tabs: Record<string, string> };
      };
      expect(file.home.tabs.my_work, locale).toBeTypeOf("string");
    }
    const fa = JSON.parse(fs.readFileSync(path.join(i18nRoot, folder, "fa", "home.json"), "utf8")) as {
      home: { tabs: Record<string, string> };
    };
    expect(fa.home.tabs.my_work).toBe("کارهای من");
  });
});
