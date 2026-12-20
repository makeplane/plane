/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TAccessCapability, TAccessRole } from "@plane/types";

/** The admin role is fixed on: it is never sent to the server and never shown as switchable. */
export const ACCESS_ADMIN_ROLE: TAccessRole = 20;

type TAccessCell = { capability: TAccessCapability; role: TAccessRole; allowed: boolean };

const cellKey = (capability: TAccessCapability, role: TAccessRole) => `${capability}:${role}`;

/**
 * The rows the user changed, in the shape the server accepts. Unchanged rows and the admin row are left out,
 * so a save writes only what moved.
 */
export const changedAccessRows = (original: TAccessCell[], edited: TAccessCell[]): TAccessCell[] => {
  const before = new Map(original.map((row) => [cellKey(row.capability, row.role), row.allowed]));
  return edited
    .filter((row) => row.role !== ACCESS_ADMIN_ROLE && before.get(cellKey(row.capability, row.role)) !== row.allowed)
    .map(({ capability, role, allowed }) => ({ capability, role, allowed }));
};

/**
 * A workspace cell is on only when the workspace allows it and the instance ceiling does too.
 * A workspace can narrow the ceiling but never widen it.
 */
export const isWorkspaceCellOn = (row: { allowed: boolean; ceiling: boolean }): boolean => row.allowed && row.ceiling;
