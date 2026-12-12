/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// components
import { PageHead } from "@/components/core/page-title";
import { TeamTeamsRoot } from "@/components/teams/teams-root";
import type { Route } from "./+types/page";

function TeamTeamsPage({ params }: Route.ComponentProps) {
  const { workspaceSlug } = params;

  return (
    <>
      <PageHead title="Teams" />
      <div className="relative h-full w-full overflow-hidden overflow-y-auto">
        <TeamTeamsRoot workspaceSlug={workspaceSlug} />
      </div>
    </>
  );
}

export default TeamTeamsPage;
