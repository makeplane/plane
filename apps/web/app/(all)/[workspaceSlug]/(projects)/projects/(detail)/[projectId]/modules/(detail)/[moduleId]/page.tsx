/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import useSWR from "swr";
// plane imports
import { EmptyStateDetailed } from "@plane/blocks/empty-state";
import { useTranslation } from "@plane/i18n";
import { cn } from "@plane/utils";
// components
import { PageHead } from "@/components/core/page-title";
import { ModuleLayoutRoot } from "@/components/issues/issue-layouts/roots/module-layout-root";
import { ModuleAnalyticsSidebar } from "@/components/modules";
import { ModuleHierarchyBar } from "@/components/modules/hierarchy-bar";
// hooks
import { useModule } from "@/hooks/store/use-module";
import { useProject } from "@/hooks/store/use-project";
import { useAppRouter } from "@/hooks/use-app-router";
import useLocalStorage from "@/hooks/use-local-storage";
import type { Route } from "./+types/page";

function ModuleIssuesPage({ params }: Route.ComponentProps) {
  // router
  const router = useAppRouter();
  const { workspaceSlug, projectId, moduleId } = params;
  // store hooks
  const { fetchModuleDetails, getModuleById, isModuleHidden } = useModule();
  const { t } = useTranslation();
  const { getProjectById } = useProject();
  // const { issuesFilter } = useIssues(EIssuesStoreType.MODULE);
  // local storage
  const { setValue, storedValue } = useLocalStorage("module_sidebar_collapsed", "false");
  const isSidebarCollapsed = storedValue === "true";
  // fetching module details
  const { error } = useSWR(`CURRENT_MODULE_DETAILS_${moduleId}`, () =>
    fetchModuleDetails(workspaceSlug, projectId, moduleId)
  );
  // derived values
  const projectModule = getModuleById(moduleId);
  const project = getProjectById(projectId);
  const pageTitle = project?.name && projectModule?.name ? `${project?.name} - ${projectModule?.name}` : undefined;

  const toggleSidebar = () => {
    setValue(`${!isSidebarCollapsed}`);
  };

  // const activeLayout = issuesFilter?.issueFilters?.displayFilters?.layout;
  return (
    <>
      <PageHead title={pageTitle} />
      {error ? (
        <EmptyStateDetailed
          align="center"
          assetKey="module"
          assetClassName="size-40"
          title="Module does not exist"
          description="The module you are looking for does not exist or has been deleted."
          actions={[
            {
              label: "View other modules",
              variant: "primary",
              onClick: () => router.push(`/${workspaceSlug}/projects/${projectId}/modules`),
            },
          ]}
        />
      ) : (
        <div className="flex h-full w-full">
          <div className="flex h-full w-full flex-col overflow-hidden">
            {isModuleHidden(moduleId) && (
              <div
                role="status"
                className="border-b border-subtle bg-surface-2 px-4 py-2 text-body-xs-regular text-secondary"
              >
                {t("module.hierarchy.hidden_banner")}
              </div>
            )}
            <ModuleHierarchyBar workspaceSlug={workspaceSlug} projectId={projectId} moduleId={moduleId} />
            <div className="min-h-0 flex-1 overflow-hidden">
              <ModuleLayoutRoot />
            </div>
          </div>
          {!isSidebarCollapsed && (
            <div
              className={cn(
                "vertical-scrollbar absolute end-0 z-13 scrollbar-sm flex h-full w-[24rem] flex-shrink-0 flex-col gap-3.5 overflow-y-auto border-s border-subtle bg-surface-1 px-4 shadow-raised-200"
              )}
            >
              <ModuleAnalyticsSidebar moduleId={moduleId} handleClose={toggleSidebar} />
            </div>
          )}
        </div>
      )}
    </>
  );
}

export default observer(ModuleIssuesPage);
