/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { useParams } from "next/navigation";
// plane imports
import { EIssueFilterType, ISSUE_DISPLAY_FILTERS_BY_PAGE } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { ChevronDownOutline } from "@makeplane/propel/icons";
import type { IIssueDisplayFilterOptions, IIssueDisplayProperties } from "@plane/types";
import { EIssueLayoutTypes, EIssuesStoreType } from "@plane/types";
// components
import {
  DisplayFiltersSelection,
  FiltersDropdown,
  MobileLayoutSelection,
} from "@/components/issues/issue-layouts/filters";
import { RefreshWorkItemsButton } from "@/components/issues/refresh-button";
// hooks
import { useIssues } from "@/hooks/store/use-issues";
import { useProject } from "@/hooks/store/use-project";
import { useProjectView } from "@/hooks/store/use-project-view";

export const ProjectViewIssuesMobileHeader = observer(function ProjectViewIssuesMobileHeader() {
  const { workspaceSlug, projectId, viewId } = useParams();
  const { t } = useTranslation();
  // store hooks
  const {
    issuesFilter: { issueFilters, updateFilters },
  } = useIssues(EIssuesStoreType.PROJECT_VIEW);
  const { currentProjectDetails } = useProject();
  const { getViewById } = useProjectView();
  // derived values
  const viewDetails = viewId ? getViewById(viewId.toString()) : undefined;
  const activeLayout = issueFilters?.displayFilters?.layout;

  if (!workspaceSlug || !projectId || !viewId || !viewDetails) return null;

  const update = (
    type: EIssueFilterType.DISPLAY_FILTERS | EIssueFilterType.DISPLAY_PROPERTIES,
    value: Partial<IIssueDisplayFilterOptions> | Partial<IIssueDisplayProperties>
  ) => updateFilters(workspaceSlug.toString(), projectId.toString(), type, value, viewId.toString());

  return (
    <div className="z-[13] flex justify-end border-b border-subtle bg-surface-1 py-2 md:hidden">
      {!viewDetails.is_locked && (
        <>
          <div className="flex flex-1 items-center justify-center">
            <MobileLayoutSelection
              layouts={[
                EIssueLayoutTypes.LIST,
                EIssueLayoutTypes.KANBAN,
                EIssueLayoutTypes.CALENDAR,
                EIssueLayoutTypes.SPREADSHEET,
                EIssueLayoutTypes.GANTT,
              ]}
              onChange={(layout) => update(EIssueFilterType.DISPLAY_FILTERS, { layout })}
              activeLayout={activeLayout}
            />
          </div>
          <div className="flex flex-1 items-center justify-center border-l border-subtle">
            <FiltersDropdown
              title={t("common.display")}
              placement="bottom-end"
              menuButton={
                <span className="flex items-center text-body-xs-regular text-secondary">
                  {t("common.display")}
                  <ChevronDownOutline className="ml-2 h-4 w-4 text-secondary" />
                </span>
              }
            >
              <DisplayFiltersSelection
                layoutDisplayFiltersOptions={
                  activeLayout ? ISSUE_DISPLAY_FILTERS_BY_PAGE.issues.layoutOptions[activeLayout] : undefined
                }
                displayFilters={issueFilters?.displayFilters ?? {}}
                handleDisplayFiltersUpdate={(value) => update(EIssueFilterType.DISPLAY_FILTERS, value)}
                displayProperties={issueFilters?.displayProperties ?? {}}
                handleDisplayPropertiesUpdate={(value) => update(EIssueFilterType.DISPLAY_PROPERTIES, value)}
                cycleViewDisabled={!currentProjectDetails?.cycle_view}
                moduleViewDisabled={!currentProjectDetails?.module_view}
              />
            </FiltersDropdown>
          </div>
        </>
      )}
      <div className="flex shrink-0 items-center justify-center border-l border-subtle px-2">
        <RefreshWorkItemsButton storeType={EIssuesStoreType.PROJECT_VIEW} />
      </div>
    </div>
  );
});
