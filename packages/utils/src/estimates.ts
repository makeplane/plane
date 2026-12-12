/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane web constants
import { EEstimateSystem } from "@plane/constants";

export const isEstimatePointValuesRepeated = (
  estimatePoints: string[],
  estimateType: EEstimateSystem,
  newEstimatePoint?: string
) => {
  const currentEstimatePoints = estimatePoints.map((estimatePoint) => estimatePoint.trim());
  let isRepeated = false;

  if (newEstimatePoint === undefined) {
    if (estimateType === EEstimateSystem.CATEGORIES) {
      const points = new Set(currentEstimatePoints);
      if (points.size != currentEstimatePoints.length) isRepeated = true;
    } else if ([EEstimateSystem.POINTS, EEstimateSystem.TIME, EEstimateSystem.COST].includes(estimateType)) {
      currentEstimatePoints.map((point) => {
        if (Number(point) === Number(newEstimatePoint)) isRepeated = true;
      });
    }
  } else {
    if (estimateType === EEstimateSystem.CATEGORIES) {
      currentEstimatePoints.map((point) => {
        if (point === newEstimatePoint.trim()) isRepeated = true;
      });
    } else if ([EEstimateSystem.POINTS, EEstimateSystem.TIME, EEstimateSystem.COST].includes(estimateType)) {
      currentEstimatePoints.map((point) => {
        if (Number(point) === Number(newEstimatePoint.trim())) isRepeated = true;
      });
    }
  }

  return isRepeated;
};

// A rial amount is followed by the Persian word, isolated so that it does not reorder the numbers
// around it in left-to-right text. Other currencies show their code.
const CURRENCY_SUFFIX: Record<string, string> = { IRR: "⁨ریال⁩" };

const TIME_UNIT_SUFFIX: Record<string, string> = { hour: "h", day: "d", week: "w", month: "mo" };

/** Display text of a stored point value: time and cost are plain numbers with a unit. */
export const formatEstimateValue = (
  value: string | undefined,
  estimate: { type?: string; currency?: string; time_unit?: string } | undefined
): string => {
  if (!value) return "";
  if (estimate?.type === EEstimateSystem.TIME)
    return `${Number(value).toLocaleString("en-US")}${TIME_UNIT_SUFFIX[estimate.time_unit || "hour"]}`;
  if (estimate?.type === EEstimateSystem.COST)
    return [Number(value).toLocaleString("en-US"), CURRENCY_SUFFIX[estimate.currency ?? ""] ?? estimate.currency]
      .filter(Boolean)
      .join(" ");
  return value;
};
