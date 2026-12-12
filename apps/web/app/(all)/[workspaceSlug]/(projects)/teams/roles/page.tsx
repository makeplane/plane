/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// components
import { PageHead } from "@/components/core/page-title";
import { TeamRolesRoot } from "@/components/teams/roles-root";
import type { Route } from "./+types/page";

function TeamRolesPage({ params }: Route.ComponentProps) {
  const { workspaceSlug } = params;

  return (
    <>
      <PageHead title="Roles" />
      <div className="relative h-full w-full overflow-hidden overflow-y-auto">
        <TeamRolesRoot workspaceSlug={workspaceSlug} />
      </div>
    </>
  );
}

export default TeamRolesPage;
