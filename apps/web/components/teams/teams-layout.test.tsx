/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

vi.mock("react-router", () => ({ Outlet: () => <div>PAGE</div> }));
vi.mock("@/components/core/app-header", () => ({ AppHeader: () => null }));
vi.mock("@/app/(all)/[workspaceSlug]/(projects)/teams/header", () => ({ TeamsHeader: () => null }));

import TeamsLayout from "@/app/(all)/[workspaceSlug]/(projects)/teams/layout";

describe("TeamsLayout", () => {
  // The members table's sticky header has the same z-index as the sidebar. Without its own stacking context
  // the page paints that header over the sidebar wherever the sidebar lies on top of the page (phones, tablets).
  it("keeps the layers of its pages inside the page area", () => {
    render(<TeamsLayout />);

    expect(screen.getByText("PAGE").parentElement?.className.split(" ")).toContain("isolate");
  });
});
