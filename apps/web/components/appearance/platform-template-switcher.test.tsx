/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { PLATFORM_TEMPLATE_STORAGE_KEY } from "@/helpers/platform-template";
import { PlatformTemplateSwitcher } from "./platform-template-switcher";

const option = { title: "Templates", description: "Choose the UI kit template used across the platform." };

describe("PlatformTemplateSwitcher", () => {
  beforeEach(() => {
    window.localStorage.clear();
    document.documentElement.removeAttribute("data-ds-template");
  });

  it("shows the saved template", async () => {
    window.localStorage.setItem(PLATFORM_TEMPLATE_STORAGE_KEY, "modern");
    render(<PlatformTemplateSwitcher option={option} />);

    expect(screen.getByText(option.description)).toBeTruthy();
    expect(await screen.findByText("Modern")).toBeTruthy();
  });

  it("saves and applies the template the user picks", async () => {
    const user = userEvent.setup();
    render(<PlatformTemplateSwitcher option={option} />);

    await user.click(await screen.findByRole("combobox"));
    await user.click(await screen.findByRole("option", { name: "Modern" }));

    await waitFor(() => expect(window.localStorage.getItem(PLATFORM_TEMPLATE_STORAGE_KEY)).toBe("modern"));
    expect(document.documentElement.getAttribute("data-ds-template")).toBe("modern");
  });
});
