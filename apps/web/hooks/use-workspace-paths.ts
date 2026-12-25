/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useParams, usePathname } from "next/navigation";

/**
 * Custom hook to detect different workspace paths
 * @returns Object containing boolean flags for different workspace paths
 */
export const useWorkspacePaths = () => {
  const { workspaceSlug } = useParams();
  const pathname = usePathname();

  const isSettingsPath = pathname.includes(`/${workspaceSlug}/settings`);
  const isWikiPath = pathname.includes(`/${workspaceSlug}/wiki`);
  const isAiPath = pathname.includes(`/${workspaceSlug}/pi-chat`);
  const isProjectsPath = pathname.includes(`/${workspaceSlug}/`) && !isWikiPath && !isAiPath && !isSettingsPath;
  const isNotificationsPath = pathname.includes(`/${workspaceSlug}/notifications`);
  // The Work Spaces hub of the Modern app rail: the workspace sub-menus (Workspace chat, Dashboard, Views, Analytics, Archives).
  const isWorkSpacesHubPath =
    pathname.includes(`/${workspaceSlug}/dashboard`) ||
    pathname.includes(`/${workspaceSlug}/workspace-chat`) ||
    pathname.includes(`/${workspaceSlug}/workspace-views`) ||
    pathname.includes(`/${workspaceSlug}/analytics`) ||
    pathname.includes(`/${workspaceSlug}/projects/archives`);
  // The Projects hub of the Modern app rail: project pages and the project list. Archives belongs to Work Spaces.
  const isProjectsHubPath = pathname.includes(`/${workspaceSlug}/projects`) && !isWorkSpacesHubPath;
  // The Teams hub of the Modern app rail: roles and teams of the workspace.
  const isTeamsHubPath = pathname.includes(`/${workspaceSlug}/teams`);

  return {
    isSettingsPath,
    isWikiPath,
    isAiPath,
    isProjectsPath,
    isNotificationsPath,
    isProjectsHubPath,
    isWorkSpacesHubPath,
    isTeamsHubPath,
  };
};
