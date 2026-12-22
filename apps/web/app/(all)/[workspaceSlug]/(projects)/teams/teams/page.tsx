/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// components
import { useTranslation } from "@plane/i18n";
import { PageHead } from "@/components/core/page-title";
import { TeamTeamsRoot } from "@/components/teams/teams-root";
import type { Route } from "./+types/page";

function TeamTeamsPage({ params }: Route.ComponentProps) {
  const { workspaceSlug } = params;
  const { t } = useTranslation();

  return (
    <>
      <PageHead title={t("team_hub.teams")} />
      <div className="relative h-full w-full overflow-hidden overflow-y-auto">
        <TeamTeamsRoot workspaceSlug={workspaceSlug} />
      </div>
    </>
  );
}

export default TeamTeamsPage;
