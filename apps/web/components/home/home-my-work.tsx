/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useLayoutEffect, useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import useSWR from "swr";
// plane imports
import { Tab, Tabs, TabsList } from "@makeplane/propel/components/tabs";
import {
  EUserPermissions,
  EUserPermissionsLevel,
  PROFILE_ADMINS_TAB,
  PROFILE_VIEWER_TAB,
  USER_PROFILE_PROJECT_SEGREGATION,
} from "@plane/constants";
import { useTranslation } from "@plane/i18n";
// components
import { ProfileActivityView } from "@/components/profile/activity/view";
import { ProfileOverviewView } from "@/components/profile/overview/view";
import { ProfileIssuesPage } from "@/components/profile/profile-issues";
import { ProfileIssuesFilter } from "@/components/profile/profile-issues-filter";
import { ProfileUserProvider } from "@/components/profile/profile-user-context";
import { ProfileSidebar } from "@/components/profile/sidebar";
// hooks
import { useRouterParams } from "@/hooks/store/use-router-params";
import { useUser, useUserPermissions } from "@/hooks/store/user";
// services
import { UserService } from "@/services/user.service";

const userService = new UserService();

type TWorkItemsSection = "assigned" | "created" | "subscribed";
const WORK_ITEMS_SECTIONS = new Set(["assigned", "created", "subscribed"]);

/**
 * The "My work" tab of the Home page: everything the Your work page of the current user shows, in
 * the same tabs (summary, assigned, created, subscribed, activity) with the profile beside it.
 */
export const HomeMyWork = observer(function HomeMyWork() {
  const { workspaceSlug: routerWorkspaceSlug } = useParams();
  const workspaceSlug = routerWorkspaceSlug?.toString();
  // states
  const [section, setSection] = useState("summary");
  // store hooks
  const { data: currentUser } = useUser();
  const { allowPermissions } = useUserPermissions();
  const { setEmbeddedUserId } = useRouterParams();
  const { t } = useTranslation();
  // derived values
  const userId = currentUser?.id;

  // The work item stores read whose work they show from the route, which has no user on this page.
  // Set before the views below run their effects, and undone when the tab goes away.
  useLayoutEffect(() => {
    setEmbeddedUserId(userId);
    return () => setEmbeddedUserId(undefined);
  }, [userId, setEmbeddedUserId]);
  const isMember = allowPermissions([EUserPermissions.ADMIN, EUserPermissions.MEMBER], EUserPermissionsLevel.WORKSPACE);
  const sections = isMember ? [...PROFILE_VIEWER_TAB, ...PROFILE_ADMINS_TAB] : PROFILE_VIEWER_TAB;
  const activeSection = sections.some((tab) => tab.key === section) ? section : "summary";

  const { data: userProjectsData } = useSWR(
    workspaceSlug && userId ? USER_PROFILE_PROJECT_SEGREGATION(workspaceSlug, userId) : null,
    workspaceSlug && userId ? () => userService.getUserProfileProjectsSegregation(workspaceSlug, userId) : null
  );

  if (!workspaceSlug || !userId) return null;

  const isWorkItemsSection = WORK_ITEMS_SECTIONS.has(activeSection);

  return (
    <ProfileUserProvider userId={userId} openSection={(route) => setSection(route === "" ? "summary" : route)}>
      <div className="flex h-[calc(100dvh-13rem)] min-h-[32rem] w-full flex-col overflow-hidden">
        <div className="flex shrink-0 flex-wrap items-center justify-between gap-2">
          <Tabs variant="underline" value={activeSection} onValueChange={(value) => setSection(String(value))}>
            <TabsList aria-label={t("profile.page_label")}>
              {sections.map((tab) => (
                <Tab key={tab.key} value={tab.key} label={t(tab.i18n_label)} />
              ))}
            </TabsList>
          </Tabs>
          {isWorkItemsSection && <ProfileIssuesFilter />}
        </div>
        <div className="flex min-h-0 flex-1 flex-row overflow-hidden">
          <div className="min-w-0 flex-1 overflow-auto">
            {activeSection === "summary" && <ProfileOverviewView />}
            {isWorkItemsSection && <ProfileIssuesPage type={activeSection as TWorkItemsSection} userId={userId} />}
            {activeSection === "activity" && <ProfileActivityView />}
          </div>
          <ProfileSidebar userProjectsData={userProjectsData} />
        </div>
      </div>
    </ProfileUserProvider>
  );
});
