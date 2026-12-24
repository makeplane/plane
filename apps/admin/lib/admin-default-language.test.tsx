/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { IInstance } from "@plane/types";
import { ADMIN_MESSAGES } from "@/i18n/admin-messages";
import { GeneralConfigurationForm } from "../app/(all)/(dashboard)/general/form";

const updateInstanceInfo = vi.fn().mockResolvedValue(undefined);
const updateInstanceConfigurations = vi.fn().mockResolvedValue([]);

vi.mock("@/hooks/store", () => ({
  useInstance: () => ({ updateInstanceInfo, updateInstanceConfigurations }),
}));

const instance = { instance_name: "Acme", instance_id: "abc" } as IInstance;

// jsdom has no PointerEvent or element animations, which the select uses
vi.stubGlobal("PointerEvent", window.MouseEvent);
Object.assign(Element.prototype, { getAnimations: () => [] });

afterEach(cleanup);

describe("default language on the general page", () => {
  it("shows the saved language and saves nothing until it changes", () => {
    render(<GeneralConfigurationForm instance={instance} instanceAdmins={[]} defaultLanguage="fa" />);

    expect(screen.getByText(ADMIN_MESSAGES.fa["general.default_language"])).toBeTruthy();
    expect(screen.getByText("فارسی")).toBeTruthy();
    expect(screen.getByRole("button", { name: ADMIN_MESSAGES.fa["common.save_changes"] })).toHaveProperty(
      "disabled",
      true
    );
  });

  it("saves only the language when only the language changes", async () => {
    render(<GeneralConfigurationForm instance={instance} instanceAdmins={[]} defaultLanguage="en" />);

    fireEvent.click(screen.getByRole("combobox"));
    const option = await screen.findByRole("option", { name: "فارسی" });
    // the select ignores a bare click: it wants the press that started on the option
    fireEvent.pointerDown(option);
    fireEvent.click(option);
    fireEvent.click(screen.getByRole("button", { name: ADMIN_MESSAGES.fa["common.save_changes"] }));

    await waitFor(() => expect(updateInstanceConfigurations).toHaveBeenCalledWith({ DEFAULT_LANGUAGE: "fa" }));
    expect(updateInstanceInfo).not.toHaveBeenCalled();
  });
});
