/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { PlaneLockup } from "./plane-lockup";

afterEach(cleanup);

describe("PlaneLockup", () => {
  it("lays the wordmark out left to right even on a right-to-left page", () => {
    render(
      <div dir="rtl">
        <PlaneLockup />
      </div>
    );

    // an SVG <text> inherits the page direction, which would draw the name back over the mark
    expect(screen.getByRole("img", { name: "Projia" }).getAttribute("direction")).toBe("ltr");
  });
});
