/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { useParams } from "next/navigation";
// plane imports
import { useTranslation } from "@plane/i18n";
// hooks
import { useProject } from "@/hooks/store/use-project";
// local imports
import { HomeProjectReportCard } from "./home-project-report-card";
import { useWorkspaceFeatureAccess } from "./home-tabs-access";

/** Catalogue code of the project report flag (registered by billing migration 0027). */
export const PROJECT_REPORT_FLAG_CODE = "project_report";

/** Per-project statistics on the At a Glance tab: project status and module stats for a chosen attribute. */
export const HomeProjectReports = observer(function HomeProjectReports() {
  // router
  const { workspaceSlug } = useParams();
  // hooks
  const { t } = useTranslation();
  const { joinedProjectIds } = useProject();
  const { allowed } = useWorkspaceFeatureAccess(workspaceSlug?.toString(), PROJECT_REPORT_FLAG_CODE);

  // hidden while the flags load and when the workspace is refused the report
  if (!workspaceSlug || allowed !== true) return null;

  return (
    <section className="flex flex-col gap-4">
      <h2 className="text-body-md-semibold text-primary">{t("home.project_report.title")}</h2>
      {joinedProjectIds.map((projectId) => (
        <HomeProjectReportCard key={projectId} workspaceSlug={workspaceSlug.toString()} projectId={projectId} />
      ))}
    </section>
  );
});
