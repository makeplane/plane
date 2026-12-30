/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import assert from "node:assert/strict";
import { afterEach, test } from "node:test";
import { i18nInstance, setLanguage } from "./index";

const originalDocument = globalThis.document;

function setMockDocument(lang: string) {
  Object.defineProperty(globalThis, "document", {
    value: { documentElement: { lang } },
    configurable: true,
    writable: true,
  });
}

afterEach(async () => {
  await setLanguage("en");
  Object.defineProperty(globalThis, "document", {
    value: originalDocument,
    configurable: true,
    writable: true,
  });
});

test("languageChanged keeps document.documentElement.lang synced using Plane language codes", async () => {
  setMockDocument("en");

  await i18nInstance.changeLanguage("it");
  assert.equal(globalThis.document.documentElement.lang, "it");

  await i18nInstance.changeLanguage("zh-CN");
  assert.equal(globalThis.document.documentElement.lang, "zh-CN");

  // i18next canonicalizes ka-ge to ka-GE; document lang should map back to Plane's code.
  await i18nInstance.changeLanguage("ka-ge");
  assert.equal(globalThis.document.documentElement.lang, "ka-ge");

  await i18nInstance.changeLanguage("ua");
  assert.equal(globalThis.document.documentElement.lang, "ua");
});
