/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";

let mockPathname = "/";
vi.mock("next/navigation", () => ({
  useParams: () => ({ workspaceSlug: "acme" }),
  usePathname: () => mockPathname,
}));

import { useWorkspacePaths } from "./use-workspace-paths";

const detect = (pathname: string) => {
  mockPathname = pathname;
  return useWorkspacePaths();
};

describe("useWorkspacePaths hubs", () => {
  beforeEach(() => {
    mockPathname = "/";
  });

  it("puts the Work Spaces sub-menu pages in the Work Spaces hub", () => {
    expect(detect("/acme/workspace-views/all-issues/").isWorkSpacesHubPath).toBe(true);
    expect(detect("/acme/analytics/overview/").isWorkSpacesHubPath).toBe(true);
    expect(detect("/acme/projects/archives/").isWorkSpacesHubPath).toBe(true);
    expect(detect("/acme/workspace-chat/").isWorkSpacesHubPath).toBe(true);
  });

  it("puts the company dashboard in the Work Spaces hub, and project dashboards in Projects", () => {
    expect(detect("/acme/dashboard/").isWorkSpacesHubPath).toBe(true);
    const project = detect("/acme/projects/p1/dashboard/");
    expect(project.isWorkSpacesHubPath).toBe(false);
    expect(project.isProjectsHubPath).toBe(true);
  });

  it("keeps archives out of the Projects hub", () => {
    const paths = detect("/acme/projects/archives/");
    expect(paths.isProjectsHubPath).toBe(false);
  });

  it("keeps project pages in the Projects hub", () => {
    const paths = detect("/acme/projects/");
    expect(paths.isProjectsHubPath).toBe(true);
    expect(paths.isWorkSpacesHubPath).toBe(false);
  });

  it("puts the Teams pages in the Teams hub and out of Projects", () => {
    const roles = detect("/acme/teams/roles/");
    expect(roles.isTeamsHubPath).toBe(true);
    expect(roles.isProjectsHubPath).toBe(false);
    expect(roles.isWorkSpacesHubPath).toBe(false);
    expect(detect("/acme/teams/teams/").isTeamsHubPath).toBe(true);
    expect(detect("/acme/projects/").isTeamsHubPath).toBe(false);
  });

  it("leaves the Home pages in neither hub", () => {
    const paths = detect("/acme/");
    expect(paths.isProjectsHubPath).toBe(false);
    expect(paths.isWorkSpacesHubPath).toBe(false);
  });
});
