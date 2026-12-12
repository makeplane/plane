/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TWorkItemProgress } from "@plane/types";

/** Catalogue code of the progress rating flag (registered by billing migration 0028). */
export const WORK_ITEM_PROGRESS_FLAG_CODE = "work_item_progress";

/** The values one circle can set, in order: the first circle sets 20, the fifth sets 100. */
export const WORK_ITEM_PROGRESS_STEPS = [20, 40, 60, 80, 100] as const satisfies readonly TWorkItemProgress[];

/** Pastel green scale: 20 is a very light mint, 100 is a softer, deeper pastel green. */
const PROGRESS_LIGHT_RGB = [0xe8, 0xf8, 0xef] as const;
const PROGRESS_DARK_RGB = [0x00, 0x8f, 0x00] as const;

/**
 * The value after clicking the circle that sets `circleValue`: clicking the current value again
 * clears it to 0, any other click sets it.
 */
export function getProgressAfterCircleClick(
  current: TWorkItemProgress,
  circleValue: TWorkItemProgress
): TWorkItemProgress {
  return current === circleValue ? 0 : circleValue;
}

/** A circle is filled when the progress has reached its value. */
export function isProgressCircleFilled(progress: TWorkItemProgress, circleValue: TWorkItemProgress): boolean {
  return progress >= circleValue;
}

/**
 * Color for a progress step. Values between 20 and 100 are linearly interpolated from the light
 * green to the dark green, so 40, 60 and 80 fill the gradient in between.
 */
export function getProgressColor(value: TWorkItemProgress): string {
  const lowest = WORK_ITEM_PROGRESS_STEPS[0];
  const highest = WORK_ITEM_PROGRESS_STEPS[WORK_ITEM_PROGRESS_STEPS.length - 1];
  const ratio = Math.min(1, Math.max(0, (value - lowest) / (highest - lowest)));
  const channels = PROGRESS_LIGHT_RGB.map((light, index) =>
    Math.round(light + (PROGRESS_DARK_RGB[index] - light) * ratio)
  );
  return `#${channels.map((channel) => channel.toString(16).padStart(2, "0")).join("")}`;
}
