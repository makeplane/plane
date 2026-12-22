/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const { updateMemberTimeAllocation, setToast } = vi.hoisted(() => ({
  updateMemberTimeAllocation: vi.fn(),
  setToast: vi.fn(),
}));

vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("@plane/blocks/toast", () => ({ setToast }));
vi.mock("@/hooks/store/use-member", () => ({
  useMember: () => ({ project: { updateMemberTimeAllocation } }),
}));

import type { RowData } from "@/components/projects/settings/useProjectColumns";
import { TimeAllocationColumn } from "./time-allocation-column";

const row = (time_allocation_percent: number | null): RowData =>
  ({
    member: { id: "member-1" },
    original_role: 15,
    time_allocation_percent,
  }) as unknown as RowData;

const renderCell = (rowData: RowData, isAdmin: boolean) =>
  render(<TimeAllocationColumn rowData={rowData} projectId="p1" workspaceSlug="acme" isAdmin={isAdmin} />);

describe("TimeAllocationColumn", () => {
  beforeEach(() => {
    updateMemberTimeAllocation.mockReset();
    updateMemberTimeAllocation.mockResolvedValue({});
    setToast.mockReset();
  });

  it("shows the saved share read-only to someone who is not a project admin", () => {
    renderCell(row(40), false);

    expect(screen.getByText("40%")).toBeTruthy();
    expect(screen.queryByRole("combobox")).toBeNull();
  });

  it("shows a dash to a non-admin when nothing is set", () => {
    renderCell(row(null), false);

    expect(screen.getByText("—")).toBeTruthy();
  });

  it("offers 0% to 100% in steps of 10, plus an empty choice", () => {
    renderCell(row(40), true);
    const select = screen.getByRole("combobox") as HTMLSelectElement;

    const values = Array.from(select.options).map((option) => option.value);
    expect(values).toEqual(["", "0", "10", "20", "30", "40", "50", "60", "70", "80", "90", "100"]);
    expect(select.value).toBe("40");
  });

  it("saves the chosen share when a project admin picks one", async () => {
    renderCell(row(40), true);

    fireEvent.change(screen.getByRole("combobox"), { target: { value: "70" } });

    await waitFor(() => expect(updateMemberTimeAllocation).toHaveBeenCalledWith("acme", "p1", "member-1", 70));
  });

  it("clears the share when the admin picks the empty choice", async () => {
    renderCell(row(40), true);

    fireEvent.change(screen.getByRole("combobox"), { target: { value: "" } });

    await waitFor(() => expect(updateMemberTimeAllocation).toHaveBeenCalledWith("acme", "p1", "member-1", null));
  });

  it("shows the server's reason when the write is refused, and keeps the saved value shown", async () => {
    updateMemberTimeAllocation.mockRejectedValue({ error: "not in plan" });
    renderCell(row(40), true);
    const select = screen.getByRole("combobox") as HTMLSelectElement;

    fireEvent.change(select, { target: { value: "70" } });

    await waitFor(() =>
      expect(setToast).toHaveBeenCalledWith(
        expect.objectContaining({ type: "error", title: "time_allocation.save_failed", message: "not in plan" })
      )
    );
    expect(select.value).toBe("40");
  });
});
