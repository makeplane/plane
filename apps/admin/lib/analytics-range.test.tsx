/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { RevenueRangeSelect } from "../app/(all)/(dashboard)/billing/components/revenue-range-select";
import { analyticsParams } from "./analytics-range";

describe("revenue range", () => {
  afterEach(cleanup);

  it("asks the server for a fixed range by its name", () => {
    expect(analyticsParams({ range: "week" })).toEqual({ range: "week" });
  });

  it("sends the picked days as they are on the calendar, not shifted to UTC", () => {
    // local midnight, which is the previous day in UTC east of Greenwich
    const picked = { from: new Date(2026, 11, 1), to: new Date(2026, 11, 9) };
    expect(analyticsParams(picked)).toEqual({ from: "2026-12-01", to: "2026-12-09" });
  });

  it("offers week, month, three months, six months and a custom range", () => {
    render(<RevenueRangeSelect value={{ range: "6m" }} onChange={vi.fn()} />);

    const presets = screen.getAllByRole("button", { pressed: false }).map((button) => button.textContent);
    expect(presets).toEqual(["هفتگی", "ماهیانه", "۳ ماهه"]);
    expect(screen.getByRole("button", { pressed: true }).textContent).toBe("۶ ماهه");
    expect(screen.getByText("بازهٔ دلخواه")).toBeTruthy();
  });

  it("reports the range that was clicked", () => {
    const onChange = vi.fn();
    render(<RevenueRangeSelect value={{ range: "6m" }} onChange={onChange} />);

    fireEvent.click(screen.getByRole("button", { name: "هفتگی" }));

    expect(onChange).toHaveBeenCalledWith({ range: "week" });
  });
});
