/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import useSWR from "swr";
// plane imports
import { GROUP_CHOICES, USER_PROFILE_DATA } from "@plane/constants";
import { ContentWrapper } from "@plane/blocks/layout";
import type { IUserStateDistribution, TStateGroups } from "@plane/types";
// components
import { ProfileActivity } from "@/components/profile/overview/activity";
import { ProfilePriorityDistribution } from "@/components/profile/overview/priority-distribution";
import { ProfileStateDistribution } from "@/components/profile/overview/state-distribution";
import { ProfileStats } from "@/components/profile/overview/stats";
import { ProfileWorkload } from "@/components/profile/overview/workload";
// services
import { UserService } from "@/services/user.service";
// local imports
import { useProfileUser } from "../profile-user-context";

const userService = new UserService();

/** The summary of a user's work: counts, workload, distributions and recent activity. */
export function ProfileOverviewView() {
  const { workspaceSlug, userId } = useProfileUser();
  const { data: userProfile } = useSWR(
    workspaceSlug && userId ? USER_PROFILE_DATA(workspaceSlug, userId) : null,
    workspaceSlug && userId ? () => userService.getUserProfileData(workspaceSlug, userId) : null
  );

  const stateDistribution: IUserStateDistribution[] = Object.keys(GROUP_CHOICES).map((key) => {
    const group = userProfile?.state_distribution.find((g) => g.state_group === key);

    if (group) return group;
    else return { state_group: key as TStateGroups, state_count: 0 };
  });

  return (
    <ContentWrapper className="space-y-7">
      <ProfileStats userProfile={userProfile} />
      <ProfileWorkload stateDistribution={stateDistribution} />
      <div className="grid grid-cols-1 items-stretch gap-5 xl:grid-cols-2">
        <ProfilePriorityDistribution userProfile={userProfile} />
        <ProfileStateDistribution stateDistribution={stateDistribution} userProfile={userProfile} />
      </div>
      <ProfileActivity />
    </ContentWrapper>
  );
}
