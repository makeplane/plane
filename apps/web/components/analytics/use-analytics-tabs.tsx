/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useMemo } from "react";
import { useTranslation } from "@plane/i18n";
import { useWorkspaceFeatureAccess } from "@/components/home/home-tabs-access";
import { ANALYTICS_FLAG_CODE, analyticsTabKeys } from "./analytics-access";
import { getAnalyticsTabs } from "./tabs";

export const useAnalyticsTabs = (workspaceSlug: string) => {
  const { t } = useTranslation();
  const { allowed: chartsAllowed } = useWorkspaceFeatureAccess(workspaceSlug, ANALYTICS_FLAG_CODE);

  const analyticsTabs = useMemo(() => {
    const keys = analyticsTabKeys(chartsAllowed !== false);
    return getAnalyticsTabs(t).filter((tab) => keys.includes(tab.key));
  }, [t, chartsAllowed]);

  return analyticsTabs;
};
