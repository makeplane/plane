/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const mockUpdateUserProfile = vi.fn();
const mockSetToast = vi.fn();
const mockProfile = { language: "en" as string | undefined };

vi.mock("@/hooks/store/user", () => ({
  useUserProfile: () => ({
    data: mockProfile,
    updateUserProfile: mockUpdateUserProfile,
  }),
}));

vi.mock("@plane/blocks/toast", () => ({
  setToast: (...args: unknown[]) => mockSetToast(...args),
}));

import { LanguageSwitcher } from "./language-switcher";

const option = { title: "Language", description: "Choose the language used in the user interface." };

describe("LanguageSwitcher", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockProfile.language = "en";
    mockUpdateUserProfile.mockResolvedValue({ language: "en" });
  });

  it("shows the title, the description and the saved language", async () => {
    render(<LanguageSwitcher option={option} />);

    expect(screen.getByText("Language")).toBeTruthy();
    expect(screen.getByText(option.description)).toBeTruthy();
    expect(await screen.findByText("English")).toBeTruthy();
  });

  it("saves the chosen language and reports success", async () => {
    const user = userEvent.setup();
    render(<LanguageSwitcher option={option} />);

    await user.click(await screen.findByRole("combobox"));
    await user.click(await screen.findByRole("option", { name: "Français" }));

    await waitFor(() => expect(mockUpdateUserProfile).toHaveBeenCalledWith({ language: "fr" }));
    await waitFor(() => expect(mockSetToast).toHaveBeenCalledWith(expect.objectContaining({ type: "success" })));
  });

  it("reports an error when the language cannot be saved", async () => {
    mockUpdateUserProfile.mockRejectedValue(new Error("network"));
    const user = userEvent.setup();
    render(<LanguageSwitcher option={option} />);

    await user.click(await screen.findByRole("combobox"));
    await user.click(await screen.findByRole("option", { name: "Русский" }));

    await waitFor(() => expect(mockSetToast).toHaveBeenCalledWith(expect.objectContaining({ type: "error" })));
  });
});
