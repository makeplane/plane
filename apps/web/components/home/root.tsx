/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import { useParams, useSearchParams } from "next/navigation";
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
import { UserGreetingsView } from "../user/user-greetings";
import { HomeAtAGlance } from "./home-at-a-glance";
import { HomePeekOverviewsRoot } from "../issues/peek-overview/peek-overviews";
import { HomeMyWork } from "./home-my-work";
import { useHomeTabsAccess } from "./home-tabs-access";

type THomeTab = "at_a_glance" | "my_work";

const HOME_TABS: THomeTab[] = ["at_a_glance", "my_work"];

export const WorkspaceHomeView = observer(function WorkspaceHomeView() {
  // store hooks
  const { workspaceSlug } = useParams();
  const { data: currentUser } = useUser();
  const { data: currentUserProfile, updateTourCompleted } = useUserProfile();
  const { fetchWidgets } = useHome();
  const { t } = useTranslation();
  // `?tab=my_work` opens the page on that tab, which is how links to "My work" reach it
  const requestedTab = useSearchParams().get("tab");
  const [activeTab, setActiveTab] = useState<THomeTab>(HOME_TABS.find((tab) => tab === requestedTab) ?? "at_a_glance");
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

  const atAGlanceContent = <HomeAtAGlance />;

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
                {/* the greeting shares the row of the tab titles, in the middle of the page */}
                <div className="grid w-full grid-cols-1 items-center gap-2 md:grid-cols-[1fr_auto_1fr]">
                  <TabsList aria-label={t("home.tabs.label")}>
                    <Tab value="at_a_glance" label={t("home.tabs.at_a_glance")} />
                    <Tab value="my_work" label={t("home.tabs.my_work")} />
                  </TabsList>
                  <div className="justify-self-center">
                    {currentUser && <UserGreetingsView user={currentUser} compact />}
                  </div>
                  <div aria-hidden className="hidden md:block" />
                </div>
                <TabsPanel value="at_a_glance">{atAGlanceContent}</TabsPanel>
                <TabsPanel value="my_work">
                  <HomeMyWork />
                </TabsPanel>
              </Tabs>
            ) : (
              <>
                {currentUser && <UserGreetingsView user={currentUser} />}
                {atAGlanceContent}
              </>
            )}
          </div>
        </ContentWrapper>
      </>
    </>
  );
});
