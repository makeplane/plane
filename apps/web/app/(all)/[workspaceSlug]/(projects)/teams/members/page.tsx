/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// components
import { TeamMembersView } from "@/components/teams/team-members-view";
import type { Route } from "./+types/page";

function TeamMembersPage({ params }: Route.ComponentProps) {
  return <TeamMembersView workspaceSlug={params.workspaceSlug} />;
}

export default TeamMembersPage;
