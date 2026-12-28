/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import { SUPPORTED_LANGUAGES } from "../constants/language";
import { i18nInstance, setLanguage } from "./index";

for (const { value } of SUPPORTED_LANGUAGES) {
  test(`the onboarding tour loads the ${value} greeting`, async () => {
    await setLanguage(value);
    const { home }: typeof import("../locales/en/home.json") = (await import(`../locales/${value}/home.json`)).default;
    assert.equal(i18nInstance.t("home.tour.welcome"), home.tour.welcome);
    assert.match(home.tour.welcome_with_name, /\{name\}/);
  });
}
