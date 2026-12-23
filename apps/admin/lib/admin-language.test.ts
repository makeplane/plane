/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  ADMIN_LANGUAGE_STORAGE_KEY,
  DEFAULT_ADMIN_LANGUAGE,
  getAdminDirection,
  getAdminLocale,
  isAdminLanguage,
  readAdminLanguage,
  writeAdminLanguage,
} from "./admin-language";

describe("admin language store", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  afterEach(() => {
    vi.restoreAllMocks();
    window.localStorage.clear();
  });

  it("defaults to Persian when nothing is stored", () => {
    expect(DEFAULT_ADMIN_LANGUAGE).toBe("fa");
    expect(readAdminLanguage()).toBe("fa");
  });

  it("reads a stored English choice", () => {
    window.localStorage.setItem(ADMIN_LANGUAGE_STORAGE_KEY, "en");
    expect(readAdminLanguage()).toBe("en");
  });

  it("falls back to the default when the stored value is not a supported language", () => {
    window.localStorage.setItem(ADMIN_LANGUAGE_STORAGE_KEY, "de");
    expect(readAdminLanguage()).toBe("fa");
  });

  it("persists the chosen language", () => {
    writeAdminLanguage("en");
    expect(window.localStorage.getItem(ADMIN_LANGUAGE_STORAGE_KEY)).toBe("en");
    expect(readAdminLanguage()).toBe("en");
  });

  it("falls back to the default when storage throws", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    expect(readAdminLanguage()).toBe("fa");
  });

  it("does not throw when storage refuses writes", () => {
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("quota");
    });
    expect(() => writeAdminLanguage("en")).not.toThrow();
  });

  it("recognises only the supported languages", () => {
    expect(isAdminLanguage("fa")).toBe(true);
    expect(isAdminLanguage("en")).toBe(true);
    expect(isAdminLanguage("ar")).toBe(false);
    expect(isAdminLanguage(undefined)).toBe(false);
  });

  it("maps languages to text direction and number/date locale", () => {
    expect(getAdminDirection("fa")).toBe("rtl");
    expect(getAdminDirection("en")).toBe("ltr");
    expect(getAdminLocale("fa")).toBe("fa-IR");
    expect(getAdminLocale("en")).toBe("en-US");
  });
});
