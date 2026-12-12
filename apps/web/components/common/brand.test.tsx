/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { PlaneLockup, PlaneLogo } from "@plane/blocks/icons";
import { LogoSpinner } from "./logo-spinner";

afterEach(cleanup);

describe("the Projia mark", () => {
  it("writes the product name in the wordmark", () => {
    render(<PlaneLockup />);
    expect(screen.getByRole("img", { name: "Projia" }).textContent).toBe("Projia");
  });

  it("names the small mark after the product", () => {
    render(<PlaneLogo />);
    expect(screen.getByRole("img", { name: "Projia" })).toBeTruthy();
  });

  it("is what turns while the app loads, not a picture of the old logo", () => {
    const { container } = render(<LogoSpinner />);
    expect(screen.getByRole("img", { name: "Projia" })).toBeTruthy();
    expect(container.querySelector("img")).toBeNull();
  });
});
