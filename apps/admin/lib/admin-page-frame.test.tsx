/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it } from "vitest";
import { BillingRTLFrame } from "../app/(all)/(dashboard)/billing/components/billing-layout";

const show = (path: string) =>
  render(
    <MemoryRouter initialEntries={[path]}>
      <BillingRTLFrame title="Page title" description="Page description">
        <p>Page content</p>
      </BillingRTLFrame>
    </MemoryRouter>
  );

const comesBefore = (first: Element, second: Element) =>
  Boolean(first.compareDocumentPosition(second) & Node.DOCUMENT_POSITION_FOLLOWING);

describe("admin page frame", () => {
  afterEach(cleanup);

  it.each(["/billing/analytics/", "/plans-access/plans/"])(
    "puts the tabs on the first row, above the title of %s",
    (path) => {
      show(path);
      const tabs = screen.getByRole("navigation");
      const title = screen.getByRole("heading", { name: "Page title" });

      expect(comesBefore(tabs, title)).toBe(true);
      expect(comesBefore(title, screen.getByText("Page description"))).toBe(true);
      expect(screen.getAllByRole("navigation")).toHaveLength(1);
    }
  );

  it("shows the tab titles only, with no group headings", () => {
    show("/billing/analytics/");
    const tabs = screen.getByRole("navigation");
    const links = screen.getAllByRole("link");

    expect(links).toHaveLength(6);
    expect(tabs.textContent).toBe(links.map((link) => link.textContent).join(""));
  });

  it("shows no tabs on a page outside those sections", () => {
    show("/workflow/");
    expect(screen.queryByRole("navigation")).toBeNull();
  });
});
