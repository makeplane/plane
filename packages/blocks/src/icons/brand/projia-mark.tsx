/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import * as React from "react";
import { PROJIA_MARK_GRADIENT, PROJIA_MARK_PATH } from "./projia-mark-shape";

/**
 * The mark's gradient and path, for the inside of an `<svg viewBox="0 0 377 377">`. Each mark gets
 * its own gradient id: one shared id would blank every mark as soon as the first is hidden.
 */
export function ProjiaMarkShapes() {
  const gradientId = `projia-mark-${React.useId().replace(/:/g, "")}`;
  const { x1, y1, x2, y2, from, to } = PROJIA_MARK_GRADIENT;
  return (
    <>
      <defs>
        <linearGradient id={gradientId} gradientUnits="userSpaceOnUse" x1={x1} y1={y1} x2={x2} y2={y2}>
          <stop offset="0" stopColor={from} />
          <stop offset="1" stopColor={to} />
        </linearGradient>
      </defs>
      <path fill={`url(#${gradientId})`} fillRule="evenodd" d={PROJIA_MARK_PATH} />
    </>
  );
}
