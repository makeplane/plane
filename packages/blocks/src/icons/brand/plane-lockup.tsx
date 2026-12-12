/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import * as React from "react";

export type PlaneLockupProps = React.ComponentPropsWithoutRef<"svg">;

/** The product's name as a wordmark, until it has a designed logo. */
export function PlaneLockup({ width = "200", height = "53", className, color = "currentColor" }: PlaneLockupProps) {
  return (
    <svg
      width={width}
      height={height}
      viewBox="0 0 200 53"
      fill={color}
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      role="img"
      aria-label="Projia"
    >
      <text
        x="0"
        y="41"
        fontSize="48"
        fontWeight="700"
        letterSpacing="-1"
        textLength="160"
        lengthAdjust="spacingAndGlyphs"
      >
        Projia
      </text>
    </svg>
  );
}
