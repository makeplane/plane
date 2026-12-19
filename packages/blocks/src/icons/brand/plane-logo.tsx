/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import * as React from "react";
import { PROJIA_MARK_VIEWBOX } from "./projia-mark-shape";
import { ProjiaMarkShapes } from "./projia-mark";

export type PlaneLogoProps = React.ComponentPropsWithoutRef<"svg">;

/** The product's mark: the Projia "P". The export keeps its upstream name so upstream screens pick it up. */
export function PlaneLogo({ width = "52", height = "52", className }: PlaneLogoProps) {
  return (
    <svg
      width={width}
      height={height}
      viewBox={PROJIA_MARK_VIEWBOX}
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      role="img"
      aria-label="Projia"
    >
      <ProjiaMarkShapes />
    </svg>
  );
}
