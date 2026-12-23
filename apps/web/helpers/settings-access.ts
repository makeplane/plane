/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

/** Which settings pages show in a menu: what the role alone allows, adjusted by the role access matrix. */

import { capabilityAllowed } from "@/hooks/use-effective-capabilities";
import type { TAccessAnswer } from "@/hooks/use-effective-capabilities";

export const isProjectSettingOpen = (answer: TAccessAnswer | undefined, key: string, isRoleAllowed: boolean) => {
  // the estimates page only manages, so the capability decides it both ways
  if (key === "estimates") return capabilityAllowed(answer, "estimate.manage", isRoleAllowed);
  // states and labels stay readable; the capability only adds people
  if (key === "states") return isRoleAllowed || capabilityAllowed(answer, "state.manage", false);
  if (key === "labels") return isRoleAllowed || capabilityAllowed(answer, "label.manage", false);
  return isRoleAllowed;
};

export const isWorkspaceSettingOpen = (answer: TAccessAnswer | undefined, key: string, isRoleAllowed: boolean) =>
  key === "export" ? capabilityAllowed(answer, "data.export", isRoleAllowed) : isRoleAllowed;
