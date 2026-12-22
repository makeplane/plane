/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { act, cleanup, render, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { i18nInstance, LANGUAGE_STORAGE_KEY } from "@plane/i18n";

import { writeAdminLanguage } from "@/lib/admin-language";
import { AdminLanguageSync } from "./admin-language-sync";

beforeEach(() => window.localStorage.clear());
afterEach(cleanup);

describe("AdminLanguageSync", () => {
  it("turns the page right to left in Persian and switches the shared components too", async () => {
    render(<AdminLanguageSync />);

    await waitFor(() => expect(document.documentElement.dir).toBe("rtl"));
    expect(document.documentElement.lang).toBe("fa");
    expect(i18nInstance.language).toBe("fa");
  });

  it("follows the switch to English", async () => {
    render(<AdminLanguageSync />);
    await waitFor(() => expect(i18nInstance.language).toBe("fa"));

    act(() => writeAdminLanguage("en"));

    await waitFor(() => expect(document.documentElement.dir).toBe("ltr"));
    expect(i18nInstance.language).toBe("en");
  });

  it("leaves the web app's saved language alone", async () => {
    window.localStorage.setItem(LANGUAGE_STORAGE_KEY, "de");
    render(<AdminLanguageSync />);

    await waitFor(() => expect(i18nInstance.language).toBe("fa"));
    expect(window.localStorage.getItem(LANGUAGE_STORAGE_KEY)).toBe("de");
  });
});
