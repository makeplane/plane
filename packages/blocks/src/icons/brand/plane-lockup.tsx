/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import * as React from "react";
import { PROJIA_MARK_VIEWBOX } from "./projia-mark-shape";
import { ProjiaMarkShapes } from "./projia-mark";

export type PlaneLockupProps = React.ComponentPropsWithoutRef<"svg">;

/** The product's logo: the mark, then its name as a wordmark in the text colour. */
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
      // the wordmark is Latin: on a right-to-left page it must not be laid out from the other side
      direction="ltr"
    >
      <svg x="0" y="0" width="53" height="53" viewBox={PROJIA_MARK_VIEWBOX}>
        <ProjiaMarkShapes />
      </svg>
      <text
        x="64"
        y="41"
        fontSize="48"
        fontWeight="700"
        letterSpacing="-1"
        textLength="136"
        lengthAdjust="spacingAndGlyphs"
      >
        Projia
      </text>
    </svg>
  );
}
