/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { useTranslation } from "@plane/i18n";
// components
import { PageHead } from "@/components/core/page-title";
import { TeamDashboardRoot } from "@/components/team-dashboard/root";
import type { Route } from "./+types/page";

function TeamDashboardPage({ params }: Route.ComponentProps) {
  const { t } = useTranslation();
  return (
    <>
      <PageHead title={t("team_dashboard.title")} />
      <TeamDashboardRoot workspaceSlug={params.workspaceSlug} />
    </>
  );
}

export default TeamDashboardPage;
