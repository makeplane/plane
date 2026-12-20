/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { changedAccessRows, isWorkspaceCellOn } from "./access-policy";

const cell = (role: 20 | 18 | 15 | 5, allowed: boolean) => ({
  capability: "work_item.delete" as const,
  role,
  allowed,
});

describe("changedAccessRows", () => {
  it("sends only the rows whose value moved", () => {
    const original = [cell(15, false), cell(18, true)];
    const edited = [cell(15, true), cell(18, true)];
    expect(changedAccessRows(original, edited)).toEqual([{ capability: "work_item.delete", role: 15, allowed: true }]);
  });

  it("never sends the admin row, even when it differs", () => {
    const original = [cell(20, true)];
    const edited = [cell(20, false)];
    expect(changedAccessRows(original, edited)).toEqual([]);
  });

  it("sends nothing when nothing changed", () => {
    const rows = [cell(15, false), cell(5, false)];
    expect(changedAccessRows(rows, rows)).toEqual([]);
  });
});

describe("isWorkspaceCellOn", () => {
  it("is on only when the workspace and the ceiling both allow it", () => {
    expect(isWorkspaceCellOn({ allowed: true, ceiling: true })).toBe(true);
    expect(isWorkspaceCellOn({ allowed: true, ceiling: false })).toBe(false);
    expect(isWorkspaceCellOn({ allowed: false, ceiling: true })).toBe(false);
  });
});
