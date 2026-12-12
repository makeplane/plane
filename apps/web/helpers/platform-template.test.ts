/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { beforeEach, describe, expect, it } from "vitest";
import {
  DEFAULT_PLATFORM_TEMPLATE,
  PLATFORM_TEMPLATE_STORAGE_KEY,
  applyPlatformTemplate,
  getPlatformTemplateOptions,
  getStoredPlatformTemplate,
  isPlatformTemplateId,
  savePlatformTemplate,
} from "./platform-template";

describe("platform template", () => {
  beforeEach(() => {
    window.localStorage.clear();
    document.documentElement.removeAttribute("data-ds-template");
  });

  it("offers only Default and Modern", () => {
    expect(getPlatformTemplateOptions().map((option) => option.id)).toEqual(["default", "modern"]);
    expect(getPlatformTemplateOptions().map((option) => option.label)).toEqual(["Projia (default)", "Modern"]);
  });

  it("accepts only the enabled template ids", () => {
    expect(isPlatformTemplateId("default")).toBe(true);
    expect(isPlatformTemplateId("modern")).toBe(true);
    expect(isPlatformTemplateId("custom")).toBe(false);
    expect(isPlatformTemplateId(null)).toBe(false);
  });

  it("falls back to the default when nothing valid is stored", () => {
    expect(getStoredPlatformTemplate()).toBe(DEFAULT_PLATFORM_TEMPLATE);

    window.localStorage.setItem(PLATFORM_TEMPLATE_STORAGE_KEY, "custom");
    expect(getStoredPlatformTemplate()).toBe(DEFAULT_PLATFORM_TEMPLATE);
  });

  it("saves the choice and applies it to the document root", () => {
    savePlatformTemplate("modern");

    expect(window.localStorage.getItem(PLATFORM_TEMPLATE_STORAGE_KEY)).toBe("modern");
    expect(document.documentElement.getAttribute("data-ds-template")).toBe("modern");
    expect(getStoredPlatformTemplate()).toBe("modern");
  });

  it("applies a template without saving it", () => {
    applyPlatformTemplate("modern");

    expect(document.documentElement.getAttribute("data-ds-template")).toBe("modern");
    expect(window.localStorage.getItem(PLATFORM_TEMPLATE_STORAGE_KEY)).toBeNull();
  });
});
