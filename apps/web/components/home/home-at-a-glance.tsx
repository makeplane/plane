/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { useParams } from "next/navigation";
// plane imports
import { cn } from "@plane/utils";
// local imports
import { DashboardWidgets } from "./home-dashboard-widgets";
import { HomeProjectReports, PROJECT_REPORT_FLAG_CODE } from "./home-project-reports";
import { useWorkspaceFeatureAccess } from "./home-tabs-access";

/**
 * The At a glance tab. On a wide page it is two columns: the first two thirds hold the project
 * reports and the last third the stickies, recents and quick links. Narrow pages stack them, reports
 * first. A workspace whose plan has no project reports keeps the single centred column of widgets.
 */
export const HomeAtAGlance = observer(function HomeAtAGlance() {
  // router
  const { workspaceSlug } = useParams();
  // the reports show while the flags load, so the columns do not jump when they arrive
  const { allowed } = useWorkspaceFeatureAccess(workspaceSlug?.toString(), PROJECT_REPORT_FLAG_CODE);
  const hasReports = allowed !== false;

  return (
    <div className="mx-auto w-full">
      <div className={cn("grid grid-cols-1 gap-6", { "lg:grid-cols-3 lg:items-start": hasReports })}>
        {hasReports && (
          <div className="min-w-0 lg:col-span-2">
            <HomeProjectReports />
          </div>
        )}
        <div className={cn("min-w-0", hasReports ? "lg:col-span-1" : "mx-auto w-full max-w-[750px]")}>
          <DashboardWidgets />
        </div>
      </div>
    </div>
  );
});
