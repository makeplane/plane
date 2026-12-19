/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import fs from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

const i18nRoot = path.resolve(__dirname, "../../../../../../packages/i18n");

// "آیتم کار" or "آیتم‌های کار" not followed by a letter: the Persian word for a work item is "آیتم کاری"
const BARE_WORK_ITEM = /(?:زیر)?آیتم(?:\u200cهای)? کار(?![\p{L}\u200c])/gu;

describe("the Persian word for a work item", () => {
  it.each(["locales", "src/locales"])('is always "آیتم کاری" (%s)', (folder) => {
    const dir = path.join(i18nRoot, folder, "fa");
    for (const file of fs.readdirSync(dir).filter((name) => name.endsWith(".json"))) {
      const text = fs.readFileSync(path.join(dir, file), "utf8");
      expect(text.match(BARE_WORK_ITEM) ?? [], file).toEqual([]);
    }
  });

  it("uses the new word where the old one was", () => {
    const text = fs.readFileSync(path.join(i18nRoot, "locales/fa/work-item.json"), "utf8");
    expect(text).toContain("آیتم کاری");
  });
});
