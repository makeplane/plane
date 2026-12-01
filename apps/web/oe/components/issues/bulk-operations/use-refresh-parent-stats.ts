/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback } from "react";
import { useParams } from "react-router";
import { useCycle } from "@/hooks/store/use-cycle";
import { useModule } from "@/hooks/store/use-module";

/**
 * Refreshes the progress of the current cycle or module after a bulk change, as the upstream cycle
 * and module stores do in their `fetchParentStats` (left out of the store interfaces).
 */
export const useRefreshParentStats = () => {
  const { workspaceSlug, projectId, cycleId, moduleId } = useParams();
  const { getCycleById, fetchCycleDetails, fetchActiveCycleProgressPro } = useCycle();
  const { fetchModuleDetails } = useModule();

  return useCallback(() => {
    if (!workspaceSlug || !projectId) return;
    if (cycleId) {
      void fetchCycleDetails(workspaceSlug, projectId, cycleId);
      if (getCycleById(cycleId)?.version === 2) void fetchActiveCycleProgressPro(workspaceSlug, projectId, cycleId);
    }
    if (moduleId) void fetchModuleDetails(workspaceSlug, projectId, moduleId);
  }, [
    cycleId,
    fetchActiveCycleProgressPro,
    fetchCycleDetails,
    fetchModuleDetails,
    getCycleById,
    moduleId,
    projectId,
    workspaceSlug,
  ]);
};
