/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
// plane imports
import { DEFAULT_GLOBAL_VIEWS_LIST, EIssueFilterType, ISSUE_DISPLAY_FILTERS_BY_PAGE } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { AddOutline, ChevronDownOutline } from "@makeplane/propel/icons";
import type { IIssueDisplayFilterOptions, IIssueDisplayProperties } from "@plane/types";
import { EIssueLayoutTypes, EIssuesStoreType } from "@plane/types";
// components
import { DisplayFiltersSelection, FiltersDropdown } from "@/components/issues/issue-layouts/filters";
import { RefreshWorkItemsButton } from "@/components/issues/refresh-button";
import { WorkItemFiltersToggle } from "@/components/work-item-filters/filters-toggle";
import { CreateUpdateWorkspaceViewModal } from "@/components/workspace/views/modal";
import { DefaultWorkspaceViewQuickActions } from "@/components/workspace/views/default-view-quick-action";
import { WorkspaceViewQuickActions } from "@/components/workspace/views/quick-action";
// hooks
import { useGlobalView } from "@/hooks/store/use-global-view";
import { useIssues } from "@/hooks/store/use-issues";

export const GlobalIssuesMobileHeader = observer(function GlobalIssuesMobileHeader() {
  const { workspaceSlug, globalViewId } = useParams();
  const { t } = useTranslation();
  const [createViewModal, setCreateViewModal] = useState(false);
  // store hooks
  const {
    issuesFilter: { filters, updateFilters },
  } = useIssues(EIssuesStoreType.GLOBAL);
  const { getViewDetailsById } = useGlobalView();

  if (!workspaceSlug || !globalViewId) return null;

  // derived values
  const issueFilters = filters[globalViewId.toString()];
  const activeLayout = issueFilters?.displayFilters?.layout ?? EIssueLayoutTypes.SPREADSHEET;
  const viewDetails = getViewDetailsById(globalViewId.toString());
  const isLocked = viewDetails?.is_locked;
  const defaultViewDetails = DEFAULT_GLOBAL_VIEWS_LIST.find((view) => view.key === globalViewId.toString());

  const update = (
    type: EIssueFilterType.DISPLAY_FILTERS | EIssueFilterType.DISPLAY_PROPERTIES,
    value: Partial<IIssueDisplayFilterOptions> | Partial<IIssueDisplayProperties>
  ) => updateFilters(workspaceSlug.toString(), undefined, type, value, globalViewId.toString());

  return (
    <div className="z-[13] flex justify-end border-b border-subtle bg-surface-1 py-2 md:hidden">
      <CreateUpdateWorkspaceViewModal isOpen={createViewModal} onClose={() => setCreateViewModal(false)} />
      {!isLocked && (
        <div className="flex flex-1 items-center justify-center">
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
              layoutDisplayFiltersOptions={ISSUE_DISPLAY_FILTERS_BY_PAGE.my_issues.layoutOptions[activeLayout]}
              displayFilters={issueFilters?.displayFilters ?? {}}
              handleDisplayFiltersUpdate={(value) => update(EIssueFilterType.DISPLAY_FILTERS, value)}
              displayProperties={issueFilters?.displayProperties ?? {}}
              handleDisplayPropertiesUpdate={(value) => update(EIssueFilterType.DISPLAY_PROPERTIES, value)}
            />
          </FiltersDropdown>
        </div>
      )}
      <div className="flex shrink-0 items-center justify-center gap-1 border-l border-subtle px-2">
        {/* the top header has no room for these on a phone, so the view name and switcher get the space instead */}
        <WorkItemFiltersToggle entityType={EIssuesStoreType.GLOBAL} entityId={globalViewId.toString()} />
        <IconButton
          variant="primary"
          size="md"
          icon={<Icon icon={AddOutline} />}
          aria-label={t("workspace_views.add_view")}
          onClick={() => setCreateViewModal(true)}
        />
        {viewDetails && <WorkspaceViewQuickActions workspaceSlug={workspaceSlug.toString()} view={viewDetails} />}
        {defaultViewDetails && (
          <DefaultWorkspaceViewQuickActions workspaceSlug={workspaceSlug.toString()} view={defaultViewDetails} />
        )}
        <RefreshWorkItemsButton storeType={EIssuesStoreType.GLOBAL} />
      </div>
    </div>
  );
});
