/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useParams } from "next/navigation";
import { useWorkspaceFeatureAccess } from "@/components/home/home-tabs-access";
import { ANALYTICS_FLAG_CODE } from "../analytics-access";
import React from "react";
import AnalyticsWrapper from "../analytics-wrapper";
import TotalInsights from "../total-insights";
import ActiveProjects from "./active-projects";
import ProjectInsights from "./project-insights";
import { TaskReport } from "./task-report/task-report";

function Overview() {
  const { workspaceSlug } = useParams();
  const { allowed: chartsAllowed } = useWorkspaceFeatureAccess(workspaceSlug?.toString(), ANALYTICS_FLAG_CODE);

  return (
    <AnalyticsWrapper i18nTitle="common.overview">
      <div className="flex flex-col gap-14">
        {/* the charts are a plan feature of their own; the task report below has its own flag */}
        {chartsAllowed !== false && (
          <>
            <TotalInsights analyticsType="overview" />
            <div className="grid grid-cols-1 gap-14 lg:grid-cols-5">
              <ProjectInsights />
              <ActiveProjects />
            </div>
          </>
        )}
        <TaskReport />
      </div>
    </AnalyticsWrapper>
  );
}

export { Overview };
