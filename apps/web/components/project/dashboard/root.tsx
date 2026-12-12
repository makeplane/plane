/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import useSWR from "swr";
// components
import { HomeProjectReportCard } from "@/components/home/home-project-report-card";
import { PROJECT_REPORT_FLAG_CODE } from "@/components/home/home-project-reports";
import { useWorkspaceFeatureAccess } from "@/components/home/home-tabs-access";
import { FEATURE_NOT_IN_PLAN_CODE } from "@/components/teams/team-errors";
// hooks
import { useProject } from "@/hooks/store/use-project";
// local imports
import { EstimateAccuracySection } from "./accuracy/section";
import { ProjectDashboardService } from "./service";
import { ProjectDashboardView } from "./view";

const dashboardService = new ProjectDashboardService();

type TProjectDashboardRootProps = {
  workspaceSlug: string;
  projectId: string;
};

export const ProjectDashboardRoot = observer(function ProjectDashboardRoot(props: TProjectDashboardRootProps) {
  const { workspaceSlug, projectId } = props;
  const { getProjectById } = useProject();
  const { allowed: isReportAllowed } = useWorkspaceFeatureAccess(workspaceSlug, PROJECT_REPORT_FLAG_CODE);
  const { data, error, isLoading, mutate } = useSWR(
    ["projectDashboard", workspaceSlug, projectId],
    () => dashboardService.retrieve(workspaceSlug, projectId),
    // the plan will not change by asking again
    { shouldRetryOnError: (failure: { code?: string }) => failure.code !== FEATURE_NOT_IN_PLAN_CODE }
  );
  // the module section follows the figures, so a refused or failed dashboard shows neither
  const showModules = !!data && isReportAllowed === true && getProjectById(projectId)?.module_view === true;

  return (
    <div className="vertical-scrollbar scrollbar-md flex h-full w-full flex-col gap-4 overflow-y-auto p-4 md:p-6">
      <ProjectDashboardView data={data} error={error} isLoading={isLoading} onRetry={() => void mutate()} />
      {/* keyed so the chosen attribute does not carry over to another project */}
      {!!data && (
        <EstimateAccuracySection key={`accuracy-${projectId}`} workspaceSlug={workspaceSlug} projectId={projectId} />
      )}
      {showModules && (
        // keyed so the chosen attribute does not carry over to another project
        <HomeProjectReportCard
          key={`modules-${projectId}`}
          workspaceSlug={workspaceSlug}
          projectId={projectId}
          variant="embedded"
        />
      )}
    </div>
  );
});
