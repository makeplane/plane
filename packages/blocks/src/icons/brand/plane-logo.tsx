/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import * as React from "react";

export type PlaneLogoProps = React.ComponentPropsWithoutRef<"svg">;

/** The product's mark: a "P". The export keeps its upstream name so upstream screens pick it up. */
export function PlaneLogo({ width = "85", height = "52", className, color = "currentColor" }: PlaneLogoProps) {
  return (
    <svg
      width={width}
      height={height}
      viewBox="0 0 85 52"
      fill={color}
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      role="img"
      aria-label="Projia"
    >
      <path
        fillRule="evenodd"
        d="M24 2h23c10.5 0 18 7 18 17s-7.5 17-18 17h-9v14H24V2Zm14 12v10h8c3 0 5-2 5-5s-2-5-5-5h-8Z"
      />
    </svg>
  );
}
