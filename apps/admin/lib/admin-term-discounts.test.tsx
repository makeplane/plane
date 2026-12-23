/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { SWRConfig } from "swr";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { BillingService } from "@plane/services";
import { TermDiscounts } from "../app/(all)/(dashboard)/billing/components/term-discounts";

// jsdom has no PointerEvent, which the button constructs on click
vi.stubGlobal("PointerEvent", window.MouseEvent);

const saved = {
  terms: [1, 2, 3, 6, 9, 12].map((months) => ({
    months,
    discount_percent: { 1: 0, 2: 0, 3: 5, 6: 10, 9: 15, 12: 20 }[months] ?? 0,
  })),
};

const show = () =>
  render(
    <SWRConfig value={{ provider: () => new Map() }}>
      <TermDiscounts />
    </SWRConfig>
  );

const inputs = async () => (await screen.findAllByRole("spinbutton")) as HTMLInputElement[];
const saveButton = () => screen.getByRole("button", { name: /ذخیره|Save/ }) as HTMLButtonElement;

describe("purchase term discounts", () => {
  beforeEach(() => {
    vi.spyOn(BillingService, "terms").mockResolvedValue(saved);
  });
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("shows the six terms with their percentages, the one month fixed", async () => {
    show();
    const fields = await inputs();

    expect(fields.map((field) => field.value)).toEqual(["0", "0", "5", "10", "15", "20"]);
    expect(fields.map((field) => field.disabled)).toEqual([true, false, false, false, false, false]);
  });

  it("saves every percentage but the fixed one", async () => {
    const update = vi.spyOn(BillingService, "updateTerms").mockResolvedValue(saved);
    show();
    fireEvent.change((await inputs())[3], { target: { value: "12" } });
    fireEvent.click(saveButton());

    expect(update).toHaveBeenCalledWith({
      terms: [
        { months: 2, discount_percent: 0 },
        { months: 3, discount_percent: 5 },
        { months: 6, discount_percent: 12 },
        { months: 9, discount_percent: 15 },
        { months: 12, discount_percent: 20 },
      ],
    });
  });

  it.each(["", "91", "-1", "2.5"])("does not save %j as a percentage", async (value) => {
    show();
    fireEvent.change((await inputs())[2], { target: { value } });

    expect(saveButton().disabled).toBe(true);
  });
});
