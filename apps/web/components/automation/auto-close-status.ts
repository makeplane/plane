/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

/**
 * The auto-close period a project actually runs with, in months. A null `closeIn` inherits the
 * workspace period; 0 is an explicit "off" for the project and is not overridden.
 */
export const getEffectiveAutoCloseMonths = (closeIn: number | null | undefined, inheritedMonths: number): number => {
  if (closeIn === null) return inheritedMonths;
  return closeIn ?? 0;
};
