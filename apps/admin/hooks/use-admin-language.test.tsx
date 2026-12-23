/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { ADMIN_LANGUAGE_STORAGE_KEY } from "@/lib/admin-language";
import { ADMIN_MESSAGES } from "@/i18n/admin-messages";
import { useAdminLanguage } from "./use-admin-language";

describe("useAdminLanguage", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  afterEach(() => {
    window.localStorage.clear();
  });

  it("starts in Persian with right-to-left direction", () => {
    const { result } = renderHook(() => useAdminLanguage());
    expect(result.current.language).toBe("fa");
    expect(result.current.dir).toBe("rtl");
    expect(result.current.locale).toBe("fa-IR");
    expect(result.current.t("common.save")).toBe(ADMIN_MESSAGES.fa["common.save"]);
  });

  it("switches language for every subscriber at once", () => {
    const first = renderHook(() => useAdminLanguage());
    const second = renderHook(() => useAdminLanguage());

    act(() => first.result.current.setLanguage("en"));

    expect(first.result.current.language).toBe("en");
    expect(second.result.current.language).toBe("en");
    expect(second.result.current.dir).toBe("ltr");
    expect(second.result.current.locale).toBe("en-US");
    expect(second.result.current.t("common.save")).toBe(ADMIN_MESSAGES.en["common.save"]);
    expect(window.localStorage.getItem(ADMIN_LANGUAGE_STORAGE_KEY)).toBe("en");
  });

  it("reads the saved choice on mount", () => {
    window.localStorage.setItem(ADMIN_LANGUAGE_STORAGE_KEY, "en");
    const { result } = renderHook(() => useAdminLanguage());
    expect(result.current.language).toBe("en");
  });
});
