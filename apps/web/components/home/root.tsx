/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import useSWR from "swr";
// plane imports
import { ContentWrapper } from "@plane/blocks/layout";
import { Tab, Tabs, TabsList, TabsPanel } from "@makeplane/propel/components/tabs";
import { useTranslation } from "@plane/i18n";
// hooks
import { useHome } from "@/hooks/store/use-home";
import { useUserProfile, useUser } from "@/hooks/store/user";
// plane web imports
import { TourRoot } from "@/components/onboarding/tour/root";
// local imports
import { DashboardWidgets } from "./home-dashboard-widgets";
import { UserGreetingsView } from "../user/user-greetings";
import { HomePeekOverviewsRoot } from "../issues/peek-overview/peek-overviews";
import { HomeMyIssues } from "./home-my-issues";
import { useHomeTabsAccess } from "./home-tabs-access";
import { HomeProjectReports } from "./home-project-reports";

type THomeTab = "at_a_glance" | "my_issues";

export const WorkspaceHomeView = observer(function WorkspaceHomeView() {
  // store hooks
  const { workspaceSlug } = useParams();
  const { data: currentUser } = useUser();
  const { data: currentUserProfile, updateTourCompleted } = useUserProfile();
  const { fetchWidgets } = useHome();
  const { t } = useTranslation();
  const [activeTab, setActiveTab] = useState<THomeTab>("at_a_glance");
  const { allowed: homeTabsAllowed } = useHomeTabsAccess(workspaceSlug?.toString());

  useSWR(
    workspaceSlug ? `HOME_DASHBOARD_WIDGETS_${workspaceSlug}` : null,
    workspaceSlug ? () => fetchWidgets(workspaceSlug?.toString()) : null,
    {
      revalidateIfStale: true,
      revalidateOnFocus: false,
      revalidateOnReconnect: true,
    }
  );

  const handleTourCompleted = async () => {
    try {
      await updateTourCompleted();
    } catch (error) {
      console.error("Error updating tour completed", error);
    }
  };

  const atAGlanceContent = (
    <div className="mx-auto w-full max-w-[750px]">
      {currentUser && <UserGreetingsView user={currentUser} />}
      <DashboardWidgets />
      <HomeProjectReports />
    </div>
  );

  // TODO: refactor loader implementation
  return (
    <>
      {currentUserProfile && !currentUserProfile.is_tour_completed && (
        <div className="fixed top-0 left-0 z-20 grid h-full w-full place-items-center overflow-y-auto bg-backdrop transition-opacity">
          <TourRoot onComplete={handleTourCompleted} />
        </div>
      )}
      <>
        <HomePeekOverviewsRoot />
        <ContentWrapper className="mx-auto scrollbar-hide gap-6 bg-surface-1 px-page-x">
          <div className="flex w-full flex-col gap-6">
            {homeTabsAllowed ? (
              <Tabs variant="underline" value={activeTab} onValueChange={(value) => setActiveTab(value as THomeTab)}>
                <TabsList aria-label={t("home.tabs.label")}>
                  <Tab value="at_a_glance" label={t("home.tabs.at_a_glance")} />
                  <Tab value="my_issues" label={t("home.tabs.my_issues")} />
                </TabsList>
                <TabsPanel value="at_a_glance">{atAGlanceContent}</TabsPanel>
                <TabsPanel value="my_issues">
                  <HomeMyIssues />
                </TabsPanel>
              </Tabs>
            ) : (
              atAGlanceContent
            )}
          </div>
        </ContentWrapper>
      </>
    </>
  );
});
