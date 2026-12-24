/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { LANGUAGE_STORAGE_KEY } from "../constants/language";
import { applyDefaultLanguage, resetLanguage } from "./default-language";
import { i18nInstance, initPromise } from "./instance";

const items = new Map<string, string>();
vi.stubGlobal("window", {});
vi.stubGlobal("localStorage", {
  getItem: (key: string) => items.get(key) ?? null,
  setItem: (key: string, value: string) => void items.set(key, value),
  removeItem: (key: string) => void items.delete(key),
});

describe("instance default language", () => {
  beforeEach(async () => {
    items.clear();
    await initPromise;
    await i18nInstance.changeLanguage("en");
  });

  it("applies to someone without a stored choice, and does not store it", async () => {
    await applyDefaultLanguage("fa");
    expect(i18nInstance.language).toBe("fa");
    expect(items.has(LANGUAGE_STORAGE_KEY)).toBe(false);
  });

  it("leaves a stored choice alone", async () => {
    items.set(LANGUAGE_STORAGE_KEY, "en");
    await applyDefaultLanguage("fa");
    expect(i18nInstance.language).toBe("en");
  });

  it("wins over a stored language once the visitor is known to be signed out", async () => {
    items.set(LANGUAGE_STORAGE_KEY, "en");
    await applyDefaultLanguage("fa", { signedOut: true });
    expect(i18nInstance.language).toBe("fa");
    expect(items.has(LANGUAGE_STORAGE_KEY)).toBe(false);
  });

  it("ignores a language the app does not offer", async () => {
    await applyDefaultLanguage("de");
    expect(i18nInstance.language).toBe("en");
  });

  it("returns to the instance default after sign-out", async () => {
    items.set(LANGUAGE_STORAGE_KEY, "fr");
    await resetLanguage("fa");
    expect(i18nInstance.language).toBe("fa");
    expect(items.has(LANGUAGE_STORAGE_KEY)).toBe(false);
  });
});
