/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const access = vi.hoisted(() => ({ dashboard: true as boolean | undefined }));

vi.mock("@/components/project/dashboard/access", () => ({
  useProjectDashboardAccess: () => access.dashboard,
}));
vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("next/navigation", () => ({ useParams: () => ({}), usePathname: () => "/acme/projects/p1/dashboard" }));
vi.mock("next/link", () => ({
  default: ({ href, children, ...props }: { href: string; children?: React.ReactNode }) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}));
vi.mock("@/hooks/store/use-app-theme", () => ({ useAppTheme: () => ({}) }));
vi.mock("@/hooks/store/use-issue-detail", () => ({ useIssueDetail: () => ({ issue: {} }) }));
vi.mock("@/hooks/store/use-project", () => ({
  useProject: () => ({ getPartialProjectById: () => ({ id: "p1" }) }),
}));
vi.mock("@/hooks/store/user", () => ({ useUserPermissions: () => ({ allowPermissions: () => true }) }));

import { ProjectNavigation } from "./project-navigation";

const renderMenu = () => render(<ProjectNavigation workspaceSlug="acme" projectId="p1" />);

describe("ProjectNavigation", () => {
  beforeEach(() => {
    access.dashboard = true;
  });

  it("lists the dashboard first and marks it as the current page", () => {
    renderMenu();

    const first = screen.getAllByRole("link")[0];
    expect(first.getAttribute("href")).toBe("/acme/projects/p1/dashboard");
    expect(first.getAttribute("aria-current")).toBe("page");
    expect(first.textContent).toBe("project_dashboard.title");
  });

  it("has no dashboard entry when the plan does not include it", () => {
    access.dashboard = false;
    renderMenu();

    expect(screen.queryByText("project_dashboard.title")).toBeNull();
    expect(screen.getByText("sidebar.work_items")).toBeTruthy();
  });
});
