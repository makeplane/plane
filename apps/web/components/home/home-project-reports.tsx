/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
// plane imports
// hooks
import { useProject } from "@/hooks/store/use-project";
// local imports
import { HomeProjectReportCard } from "./home-project-report-card";
import type { TReportProject } from "./home-project-report-card";
import { useWorkspaceFeatureAccess } from "./home-tabs-access";

/** Catalogue code of the project report flag (registered by billing migration 0027). */
export const PROJECT_REPORT_FLAG_CODE = "project_report";

/**
 * Statistics of one project on the At a Glance tab: project status, module and work item charts for a
 * chosen attribute. One frame serves every project; the project is chosen in its header.
 */
export const HomeProjectReports = observer(function HomeProjectReports() {
  // router
  const { workspaceSlug } = useParams();
  // hooks
  const { joinedProjectIds, getProjectById } = useProject();
  // state
  const [chosenProjectId, setChosenProjectId] = useState<string | undefined>(undefined);
  const { allowed } = useWorkspaceFeatureAccess(workspaceSlug?.toString(), PROJECT_REPORT_FLAG_CODE);

  // hidden while the flags load and when the workspace is refused the report
  if (!workspaceSlug || allowed !== true) return null;

  // the first project until one is chosen, and again when the chosen one is no longer joined
  const projectId =
    chosenProjectId && joinedProjectIds.includes(chosenProjectId) ? chosenProjectId : joinedProjectIds[0];
  if (!projectId) return null;
  const projects: TReportProject[] = joinedProjectIds.flatMap((id) => {
    const project = getProjectById(id);
    return project ? [{ id, name: project.name }] : [];
  });

  return (
    <HomeProjectReportCard
      workspaceSlug={workspaceSlug.toString()}
      projectId={projectId}
      projects={projects}
      onProjectChange={setChosenProjectId}
    />
  );
});
