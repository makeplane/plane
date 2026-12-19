/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { beforeEach, describe, expect, it } from "vitest";
import { PLATFORM_TEMPLATE, applyPlatformTemplate } from "./platform-template";

describe("platform template", () => {
  beforeEach(() => {
    window.localStorage.clear();
    document.documentElement.removeAttribute("data-ds-template");
  });

  it("is always Modern: there is no choice to make", () => {
    expect(PLATFORM_TEMPLATE).toBe("modern");
  });

  it("applies Modern to the document root", () => {
    applyPlatformTemplate();

    expect(document.documentElement.getAttribute("data-ds-template")).toBe("modern");
  });

  it("ignores a template an earlier version saved in this browser", () => {
    window.localStorage.setItem("plane-platform-template", "default");

    applyPlatformTemplate();

    expect(document.documentElement.getAttribute("data-ds-template")).toBe("modern");
  });
});
