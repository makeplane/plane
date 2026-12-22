/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { TMemberTimeAllocation } from "@/services/member-time-allocation.service";
import { MemberTimeAllocationCell } from "./member-time-allocation-cell";

vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));

const allocation: TMemberTimeAllocation = {
  member_id: "m1",
  total: 110,
  projects: [
    { project_id: "p1", project_name: "Alpha", percent: 60 },
    { project_id: "p2", project_name: "Beta", percent: 50 },
  ],
};

describe("MemberTimeAllocationCell", () => {
  it("shows a dash when the member has no planned time", () => {
    render(<MemberTimeAllocationCell allocation={undefined} />);
    expect(screen.getByText("—")).toBeTruthy();
  });

  it("shows the total as a chip coloured by its band", () => {
    render(<MemberTimeAllocationCell allocation={allocation} />);
    const chip = screen.getByRole("button", { name: "110%" });
    // 110 is above 100, so the red band
    expect(chip.style.color).toBe("rgb(153, 27, 27)");
  });

  it("lists each project's share when the chip is clicked", () => {
    render(<MemberTimeAllocationCell allocation={allocation} />);
    expect(screen.queryByText("Alpha")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "110%" }));

    expect(screen.getByText("Alpha")).toBeTruthy();
    expect(screen.getByText("60%")).toBeTruthy();
    expect(screen.getByText("Beta")).toBeTruthy();
    expect(screen.getByText("50%")).toBeTruthy();
    expect(screen.getByText("time_allocation.total")).toBeTruthy();
  });
});
