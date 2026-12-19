/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const profile = vi.hoisted(() => ({ data: { calendar_system: "gregorian", start_of_the_week: 0 } }));

vi.mock("@/hooks/store/user", () => ({ useUserProfile: () => profile }));

import { CalendarWeekHeader } from "./week-header";

const columns = () =>
  [...(document.querySelector(".grid")?.children ?? [])].map((column) => column.textContent).filter(Boolean);

describe("calendar layout week header", () => {
  beforeEach(() => {
    profile.data = { calendar_system: "gregorian", start_of_the_week: 0 };
  });

  it("starts on the chosen day, left to right, in the Gregorian calendar", () => {
    render(<CalendarWeekHeader isLoading={false} showWeekends />);

    const names = columns();
    expect(names).toHaveLength(7);
    expect(names[0]).toBe("Sun");
    expect(names[6]).toBe("Sat");
  });

  it.each([
    ["persian", "جمعه", "شنبه"],
    ["hijri", "الجمعة", "السبت"],
  ])("puts Saturday on the right and Friday on the left in the %s calendar", (system, friday, saturday) => {
    // whatever start of week the profile holds
    profile.data = { calendar_system: system, start_of_the_week: 0 };
    render(<CalendarWeekHeader isLoading={false} showWeekends />);

    const names = columns();
    expect(names).toHaveLength(7);
    expect(names[0]).toBe(friday);
    expect(names[6]).toBe(saturday);
  });
});
