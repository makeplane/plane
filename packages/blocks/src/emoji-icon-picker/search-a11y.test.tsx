/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { act, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { setLanguage, TranslationProvider } from "@plane/i18n";
import { EmojiRoot } from "./emoji/emoji";
import { IconRoot } from "./icon/icon-root";

vi.mock("./icon/lucide-root", () => ({ LucideIconsList: () => null }));
vi.mock("./icon/material-root", () => ({ MaterialIconList: () => null }));

describe("emoji/icon picker search fields", () => {
  it("names the icon tab search with the translated label", () => {
    render(<IconRoot defaultColor="#6d7b8a" onChange={vi.fn()} iconType="material" />);
    // Assert the explicit attribute: the accessible-name algorithm would otherwise fall back to the placeholder.
    const search = screen.getByRole("textbox", { name: "Search" });
    expect(search.getAttribute("aria-label")).toBe("Search");
    expect(search.getAttribute("placeholder")).toBe("Search");
  });

  it("names the icon tab search with the caller's placeholder", () => {
    render(<IconRoot defaultColor="#6d7b8a" onChange={vi.fn()} iconType="lucide" searchPlaceholder="Find an icon" />);
    expect(screen.getByRole("textbox", { name: "Find an icon" }).getAttribute("aria-label")).toBe("Find an icon");
  });

  it("names the emoji tab search with the translated label", () => {
    render(<EmojiRoot onChange={vi.fn()} />);
    expect(screen.getByRole("searchbox", { name: "Search" }).getAttribute("aria-label")).toBe("Search");
  });
});

it("requests localized emoji data when the language changes and falls back to English", async () => {
  // Keep the picker loading so the test never contacts the emoji CDN.
  const fetchData = vi.spyOn(globalThis, "fetch").mockImplementation(() => new Promise<Response>(() => {}));
  try {
    await setLanguage("ja");
    render(
      <TranslationProvider>
        <EmojiRoot onChange={vi.fn()} />
      </TranslationProvider>
    );
    const expectLocale = (locale: string) =>
      waitFor(() => {
        const urls = fetchData.mock.calls.map(([url]) => String(url));
        expect(urls.some((url) => url.endsWith(`/${locale}/messages.json`))).toBe(true);
        expect(urls.some((url) => url.endsWith(`/${locale}/data.json`))).toBe(true);
      });
    await expectLocale("ja");
    fetchData.mockClear();
    await act(() => setLanguage("zh-TW"));
    await expectLocale("zh-hant");
    fetchData.mockClear();
    await act(() => setLanguage("cs"));
    await expectLocale("en");
  } finally {
    fetchData.mockRestore();
    await act(() => setLanguage("en"));
  }
});
