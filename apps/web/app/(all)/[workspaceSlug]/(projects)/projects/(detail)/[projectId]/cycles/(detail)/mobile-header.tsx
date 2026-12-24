/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback, useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
// plane imports
import { EIssueFilterType, ISSUE_LAYOUTS, ISSUE_DISPLAY_FILTERS_BY_PAGE } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { BoardOutline, CalendarOutline, ChevronDownOutline, ListOutline } from "@makeplane/propel/icons";
import type { IIssueDisplayFilterOptions, IIssueDisplayProperties, EIssueLayoutTypes } from "@plane/types";
import { EIssuesStoreType } from "@plane/types";
import { Icon } from "@makeplane/propel/components/icon";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@makeplane/propel/components/menu";
// components
import { WorkItemsModal } from "@/components/analytics/work-items/modal";
import { DisplayFiltersSelection, FiltersDropdown } from "@/components/issues/issue-layouts/filters";
import { IssueLayoutIcon } from "@/components/issues/issue-layouts/layout-icon";
import { RefreshWorkItemsButton } from "@/components/issues/refresh-button";
// hooks
import { useCycle } from "@/hooks/store/use-cycle";
import { useIssues } from "@/hooks/store/use-issues";
import { useProject } from "@/hooks/store/use-project";

const SUPPORTED_LAYOUTS = [
  { key: "list", titleTranslationKey: "issue.layouts.list", icon: ListOutline },
  { key: "kanban", titleTranslationKey: "issue.layouts.kanban", icon: BoardOutline },
  { key: "calendar", titleTranslationKey: "issue.layouts.calendar", icon: CalendarOutline },
];

export const CycleIssuesMobileHeader = observer(function CycleIssuesMobileHeader() {
  // router
  const { workspaceSlug, projectId, cycleId } = useParams();
  // states
  const [analyticsModal, setAnalyticsModal] = useState(false);
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { currentProjectDetails } = useProject();
  const { getCycleById } = useCycle();
  const {
    issuesFilter: { issueFilters, updateFilters },
  } = useIssues(EIssuesStoreType.CYCLE);
  // derived values
  const activeLayout = issueFilters?.displayFilters?.layout;
  const cycleDetails = cycleId ? getCycleById(cycleId.toString()) : undefined;

  const handleLayoutChange = useCallback(
    (layout: EIssueLayoutTypes) => {
      if (!workspaceSlug || !projectId || !cycleId) return;
      updateFilters(
        workspaceSlug.toString(),
        projectId.toString(),
        EIssueFilterType.DISPLAY_FILTERS,
        { layout: layout },
        cycleId.toString()
      );
    },
    [workspaceSlug, projectId, cycleId, updateFilters]
  );

  const handleDisplayFilters = useCallback(
    (updatedDisplayFilter: Partial<IIssueDisplayFilterOptions>) => {
      if (!workspaceSlug || !projectId || !cycleId) return;
      updateFilters(
        workspaceSlug.toString(),
        projectId.toString(),
        EIssueFilterType.DISPLAY_FILTERS,
        updatedDisplayFilter,
        cycleId.toString()
      );
    },
    [workspaceSlug, projectId, cycleId, updateFilters]
  );

  const handleDisplayProperties = useCallback(
    (property: Partial<IIssueDisplayProperties>) => {
      if (!workspaceSlug || !projectId || !cycleId) return;
      updateFilters(
        workspaceSlug.toString(),
        projectId.toString(),
        EIssueFilterType.DISPLAY_PROPERTIES,
        property,
        cycleId.toString()
      );
    },
    [workspaceSlug, projectId, cycleId, updateFilters]
  );

  return (
    <>
      <WorkItemsModal
        projectDetails={currentProjectDetails}
        isOpen={analyticsModal}
        onClose={() => setAnalyticsModal(false)}
        cycleDetails={cycleDetails ?? undefined}
      />
      <div className="flex justify-evenly border-b border-subtle bg-surface-1 py-2 md:hidden">
        <Menu>
          <MenuTrigger
            render={
              <button type="button" className="flex flex-grow justify-center text-body-xs-regular text-secondary" />
            }
          >
            {t("common.layout")}
          </MenuTrigger>
          <MenuContent side="bottom" align="start">
            {SUPPORTED_LAYOUTS.map((layout, index) => (
              <MenuItem
                key={layout.key}
                label={t(layout.titleTranslationKey)}
                icon={<Icon icon={<IssueLayoutIcon layout={ISSUE_LAYOUTS[index].key} className="size-3" />} />}
                onClick={() => {
                  handleLayoutChange(ISSUE_LAYOUTS[index].key);
                }}
              />
            ))}
          </MenuContent>
        </Menu>
        <div className="flex flex-grow items-center justify-center border-l border-subtle text-body-xs-regular text-secondary">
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
              handleDisplayFiltersUpdate={handleDisplayFilters}
              displayProperties={issueFilters?.displayProperties ?? {}}
              handleDisplayPropertiesUpdate={handleDisplayProperties}
              ignoreGroupedFilters={["cycle"]}
              cycleViewDisabled={!currentProjectDetails?.cycle_view}
              moduleViewDisabled={!currentProjectDetails?.module_view}
            />
          </FiltersDropdown>
        </div>

        <button
          type="button"
          onClick={() => setAnalyticsModal(true)}
          className="flex flex-grow items-center justify-center border-l border-subtle text-body-xs-regular text-secondary"
        >
          {t("common.analytics")}
        </button>
        <div className="flex shrink-0 items-center justify-center border-l border-subtle px-2">
          <RefreshWorkItemsButton storeType={EIssuesStoreType.CYCLE} />
        </div>
      </div>
    </>
  );
});
