/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
// plane imports
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { RefreshOutline } from "@makeplane/propel/icons";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import { EIssuesStoreType } from "@plane/types";
// hooks
import { useIssues } from "@/hooks/store/use-issues";

export type TRefreshableStoreType =
  | EIssuesStoreType.PROJECT
  | EIssuesStoreType.PROJECT_VIEW
  | EIssuesStoreType.CYCLE
  | EIssuesStoreType.MODULE
  | EIssuesStoreType.GLOBAL;

type Props = {
  storeType: TRefreshableStoreType;
};

/** Re-fetches the work items on screen, keeping the current filters, grouping and layout. */
export const RefreshWorkItemsButton = observer(function RefreshWorkItemsButton({ storeType }: Props) {
  const [isRefreshing, setIsRefreshing] = useState(false);
  const { t } = useTranslation();
  const params = useParams();
  const { issues: projectIssues } = useIssues(EIssuesStoreType.PROJECT);
  const { issues: viewIssues } = useIssues(EIssuesStoreType.PROJECT_VIEW);
  const { issues: cycleIssues } = useIssues(EIssuesStoreType.CYCLE);
  const { issues: moduleIssues } = useIssues(EIssuesStoreType.MODULE);
  const { issues: workspaceIssues } = useIssues(EIssuesStoreType.GLOBAL);

  const workspaceSlug = params.workspaceSlug?.toString();
  const projectId = params.projectId?.toString();
  const viewId = params.viewId?.toString();
  const cycleId = params.cycleId?.toString();
  const moduleId = params.moduleId?.toString();
  const globalViewId = params.globalViewId?.toString();

  const store = {
    [EIssuesStoreType.PROJECT]: projectIssues,
    [EIssuesStoreType.PROJECT_VIEW]: viewIssues,
    [EIssuesStoreType.CYCLE]: cycleIssues,
    [EIssuesStoreType.MODULE]: moduleIssues,
    [EIssuesStoreType.GLOBAL]: workspaceIssues,
  }[storeType];

  const refetch = async () => {
    if (!workspaceSlug) return;

    switch (storeType) {
      case EIssuesStoreType.PROJECT:
        if (projectId) await projectIssues.fetchIssuesWithExistingPagination(workspaceSlug, projectId, "refresh");
        break;
      case EIssuesStoreType.PROJECT_VIEW:
        if (projectId && viewId)
          await viewIssues.fetchIssuesWithExistingPagination(workspaceSlug, projectId, viewId, "refresh");
        break;
      case EIssuesStoreType.CYCLE:
        if (projectId && cycleId)
          await cycleIssues.fetchIssuesWithExistingPagination(workspaceSlug, projectId, "refresh", cycleId);
        break;
      case EIssuesStoreType.MODULE:
        if (projectId && moduleId)
          await moduleIssues.fetchIssuesWithExistingPagination(workspaceSlug, projectId, "refresh", moduleId);
        break;
      case EIssuesStoreType.GLOBAL:
        if (globalViewId)
          await workspaceIssues.fetchIssuesWithExistingPagination(workspaceSlug, globalViewId, "refresh");
        break;
    }
  };

  const handleRefresh = async () => {
    if (isRefreshing) return;
    setIsRefreshing(true);
    const request = refetch();
    // the signal of the request just started: a newer fetch aborting it is not a failure
    const { signal } = store.controller;
    try {
      await request;
    } catch (_error) {
      if (!signal.aborted)
        setToast({ type: "error", title: t("common.error.label"), message: t("common.something_went_wrong") });
    } finally {
      setIsRefreshing(false);
    }
  };

  return (
    <IconButton
      variant="secondary"
      size="md"
      icon={<Icon icon={RefreshOutline} />}
      aria-label={t("refresh")}
      loading={isRefreshing}
      // there is nothing to re-fetch until a first load has succeeded
      disabled={!store.paginationOptions}
      onClick={handleRefresh}
    />
  );
});
