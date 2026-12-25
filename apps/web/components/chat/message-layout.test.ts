/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import type { TChatMessage } from "@plane/types";
import { arrangeMessages } from "./message-layout";

const message = (id: string, sender_id: string, created_at: string) => ({ id, sender_id, created_at }) as TChatMessage;

describe("arrangeMessages", () => {
  it("joins what one person writes in a row, and starts again for another person or after a pause", () => {
    const rows = arrangeMessages([
      message("1", "a", "2026-12-25T10:00:00"),
      message("2", "a", "2026-12-25T10:02:00"),
      message("3", "b", "2026-12-25T10:03:00"),
      message("4", "b", "2026-12-25T10:30:00"),
    ]);

    expect(rows.map((row) => [row.isFirst, row.isLast])).toEqual([
      [true, false],
      [false, true],
      [true, true],
      [true, true],
    ]);
  });

  it("marks the first message of each day and does not join across midnight", () => {
    const rows = arrangeMessages([
      message("1", "a", "2026-12-24T23:59:00"),
      message("2", "a", "2026-12-25T00:01:00"),
      message("3", "a", "2026-12-25T00:02:00"),
    ]);

    expect(rows.map((row) => row.startsDay)).toEqual([true, true, false]);
    expect(rows[0].isLast).toBe(true);
    expect(rows[1].isFirst).toBe(true);
  });
});
