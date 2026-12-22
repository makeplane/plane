/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { SidebarAddButton } from "./add-button";

describe("SidebarAddButton", () => {
  it("is the primary button of the design system, in the accent colour", () => {
    render(<SidebarAddButton label="New work item" onClick={() => {}} />);

    const button = screen.getByRole("button", { name: "New work item" });
    expect(button.getAttribute("data-variant")).toBe("primary");
  });
});
