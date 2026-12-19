/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import useSWR from "swr";
// plane imports
import { useTranslation } from "@plane/i18n";
import type { TMindmap } from "@plane/types";
// components
import { MindmapCanvas } from "@/components/mindmap";
import { PageHead } from "@/components/core/page-title";
// hooks
import { useProject } from "@/hooks/store/use-project";
// services
import { MindmapService } from "@/services/mindmap.service";
import type { Route } from "./+types/page";

const mindmapService = new MindmapService();

function ProjectMindmapDetailPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId, mindmapId } = params;
  // i18n
  const { t } = useTranslation();
  // store hooks
  const { getProjectById } = useProject();
  // fetching (same SWR key as the canvas hook, so the request is shared)
  const { data: mindmap, error } = useSWR<TMindmap>(["mindmap", workspaceSlug, projectId, mindmapId], () =>
    mindmapService.retrieve(workspaceSlug, projectId, mindmapId)
  );
  // derived values
  const project = getProjectById(projectId);
  const pageTitle = project?.name && mindmap?.name ? `${project.name} - ${mindmap.name}` : undefined;
  const isTurnedOff = project?.mindmap_view === false;

  return (
    <>
      <PageHead title={pageTitle} />
      <div className="flex h-full w-full flex-col">
        {mindmap && !isTurnedOff && (
          <div className="truncate border-b border-subtle px-4 py-2 text-body-sm-medium text-primary">
            {mindmap.name}
          </div>
        )}
        {isTurnedOff ? (
          <p className="p-6 text-13 text-tertiary">{t("mindmap.disabled")}</p>
        ) : error ? (
          <p className="p-6 text-13 text-tertiary">{t("common.something_went_wrong_please_try_again")}</p>
        ) : (
          <div className="relative min-h-0 w-full flex-1">
            <MindmapCanvas workspaceSlug={workspaceSlug} projectId={projectId} mindmapId={mindmapId} />
          </div>
        )}
      </div>
    </>
  );
}

export default observer(ProjectMindmapDetailPage);
