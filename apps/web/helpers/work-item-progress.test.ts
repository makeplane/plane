/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TWorkItemProgress } from "@plane/types";
import { describe, expect, it } from "vitest";
import {
  WORK_ITEM_PROGRESS_STEPS,
  getProgressAfterCircleClick,
  getProgressColor,
  isProgressCircleFilled,
} from "./work-item-progress";

describe("WORK_ITEM_PROGRESS_STEPS", () => {
  it("maps the five circles to 20, 40, 60, 80 and 100", () => {
    expect([...WORK_ITEM_PROGRESS_STEPS]).toEqual([20, 40, 60, 80, 100]);
  });
});

describe("getProgressAfterCircleClick", () => {
  it.each([
    [0, 20, 20],
    [0, 60, 60],
    [0, 100, 100],
    [20, 60, 60],
    [100, 20, 20],
    [80, 100, 100],
  ] as const)("from %i, clicking the circle for %i sets %i", (current, circle, expected) => {
    expect(getProgressAfterCircleClick(current, circle)).toBe(expected);
  });

  it.each([20, 40, 60, 80, 100] as const)("clicking the current value %i again clears it to 0", (value) => {
    expect(getProgressAfterCircleClick(value, value)).toBe(0);
  });
});

describe("isProgressCircleFilled", () => {
  it("fills the chosen circle and every circle before it", () => {
    expect(WORK_ITEM_PROGRESS_STEPS.map((step) => isProgressCircleFilled(60, step))).toEqual([
      true,
      true,
      true,
      false,
      false,
    ]);
  });

  it("fills nothing at 0", () => {
    expect(WORK_ITEM_PROGRESS_STEPS.every((step) => !isProgressCircleFilled(0, step))).toBe(true);
  });
});

/** Red, green and blue channel values of a #rrggbb color. */
const channelsOf = (hex: string): number[] => [1, 3, 5].map((offset) => parseInt(hex.slice(offset, offset + 2), 16));

describe("getProgressColor", () => {
  it("uses very light green for 20", () => {
    expect(getProgressColor(20)).toBe("#e8f8ef");
  });

  it("uses strong dark green for 100", () => {
    expect(getProgressColor(100)).toBe("#008f00");
  });

  it("gives 40, 60 and 80 channel values between the two ends", () => {
    const light = channelsOf(getProgressColor(20));
    const dark = channelsOf(getProgressColor(100));
    for (const value of [40, 60, 80] as const) {
      const channels = channelsOf(getProgressColor(value));
      channels.forEach((channel, index) => {
        expect(channel).toBeGreaterThanOrEqual(Math.min(light[index], dark[index]));
        expect(channel).toBeLessThanOrEqual(Math.max(light[index], dark[index]));
      });
    }
  });

  it("gets darker as the value grows", () => {
    const brightness = [20, 40, 60, 80, 100].map((value) =>
      channelsOf(getProgressColor(value as TWorkItemProgress)).reduce((sum, channel) => sum + channel, 0)
    );
    const darker = brightness.slice(1).map((level, index) => level < brightness[index]);
    expect(darker.every(Boolean)).toBe(true);
  });
});
