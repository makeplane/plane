/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useProjectManagerAccess } from "@/components/project/use-project-manager-access";
import { useProjectCapabilities } from "@/hooks/use-effective-capabilities";

/**
 * Whether the title of an existing work item can be edited. `fallback` is what a control does while the role
 * access matrix is off, when that is not the manager rule.
 */

export const useCanRenameWorkItem = (
  workspaceSlug: string | undefined,
  projectId: string | null | undefined,
  fallback?: boolean
): boolean => {
  const { isManager } = useProjectManagerAccess(workspaceSlug, projectId ?? undefined);
  const { hasCapability } = useProjectCapabilities(workspaceSlug, projectId);
  return hasCapability("work_item.rename", fallback ?? isManager);
};
