/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// plane imports
import { EUserPermissionsLevel, EUserPermissions } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { EmptyStateDetailed } from "@plane/blocks/empty-state";
import { ContentWrapper } from "@plane/blocks/layout";
// components
import { calculateTotalFilters } from "@plane/utils";
import { ProjectsLoader } from "@/components/ui/loader/projects-loader";
// hooks
import { useCommandPalette } from "@/hooks/store/use-command-palette";
import { useProject } from "@/hooks/store/use-project";
import { useProjectFilter } from "@/hooks/store/use-project-filter";
import { useUserPermissions } from "@/hooks/store/user";
// local imports
import { ProjectCard } from "./card";

type TProjectCardListProps = {
  totalProjectIds?: string[];
  filteredProjectIds?: string[];
};

export const ProjectCardList = observer(function ProjectCardList(props: TProjectCardListProps) {
  const { totalProjectIds: totalProjectIdsProps, filteredProjectIds: filteredProjectIdsProps } = props;
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { toggleCreateProjectModal } = useCommandPalette();
  const {
    loader,
    fetchStatus,
    workspaceProjectIds: storeWorkspaceProjectIds,
    filteredProjectIds: storeFilteredProjectIds,
    getProjectById,
  } = useProject();
  const { currentWorkspaceDisplayFilters, currentWorkspaceFilters, searchQuery } = useProjectFilter();
  const { allowPermissions } = useUserPermissions();

  // derived values
  const workspaceProjectIds = totalProjectIdsProps ?? storeWorkspaceProjectIds;
  const filteredProjectIds = filteredProjectIdsProps ?? storeFilteredProjectIds;

  // permissions
  const canPerformEmptyStateActions = allowPermissions(
    [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
    EUserPermissionsLevel.WORKSPACE
  );

  if (!filteredProjectIds || !workspaceProjectIds || loader === "init-loader" || fetchStatus !== "complete")
    return <ProjectsLoader />;

  if (workspaceProjectIds?.length === 0 && !currentWorkspaceDisplayFilters?.archived_projects)
    return (
      <EmptyStateDetailed
        title={t("workspace_projects.empty_state.general.title")}
        description={t("workspace_projects.empty_state.general.description")}
        assetKey="project"
        assetClassName="size-40"
        actions={[
          {
            label: t("workspace_projects.empty_state.general.primary_button.text"),
            onClick: () => {
              toggleCreateProjectModal(true);
            },
            disabled: !canPerformEmptyStateActions,
            variant: "primary",
          },
        ]}
      />
    );

  if (filteredProjectIds.length === 0) {
    const hasNoFilters =
      calculateTotalFilters(currentWorkspaceFilters ?? {}) === 0 &&
      !searchQuery &&
      !currentWorkspaceDisplayFilters?.my_projects;
    const isArchivedEmpty = currentWorkspaceDisplayFilters?.archived_projects && hasNoFilters;
    const isCompletedEmpty =
      !currentWorkspaceDisplayFilters?.archived_projects &&
      currentWorkspaceDisplayFilters?.completion_status === "completed" &&
      hasNoFilters;
    const isUncompletedEmpty =
      !currentWorkspaceDisplayFilters?.archived_projects &&
      currentWorkspaceDisplayFilters?.completion_status === "uncompleted" &&
      hasNoFilters;

    let title = t("common_empty_state.search.title");
    let description = t("common_empty_state.search.description");
    let assetKey: "archive" | "project" | "search" = "search";

    if (isArchivedEmpty) {
      title = t("workspace_empty_state.projects_archived.title");
      description = t("workspace_empty_state.projects_archived.description");
      assetKey = "archive";
    } else if (isCompletedEmpty) {
      title = t("workspace_projects.empty_state.completed.title");
      description = t("workspace_projects.empty_state.completed.description");
      assetKey = "project";
    } else if (isUncompletedEmpty) {
      title = t("workspace_projects.empty_state.uncompleted.title");
      description = t("workspace_projects.empty_state.uncompleted.description");
      assetKey = "project";
    }

    return <EmptyStateDetailed title={title} description={description} assetKey={assetKey} assetClassName="size-40" />;
  }

  return (
    <ContentWrapper>
      <div className="grid grid-cols-1 gap-8 md:grid-cols-2 lg:grid-cols-3">
        {filteredProjectIds.map((projectId) => {
          const projectDetails = getProjectById(projectId);
          if (!projectDetails) return;
          return <ProjectCard key={projectDetails.id} project={projectDetails} />;
        })}
      </div>
    </ContentWrapper>
  );
});
