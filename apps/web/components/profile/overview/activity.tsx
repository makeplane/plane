/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import useSWR from "swr";
// ui
import { useTranslation } from "@plane/i18n";
import { Avatar } from "@makeplane/propel/components/avatar";
import { EmptyStateCompact } from "@plane/blocks/empty-state";
import { Card } from "@plane/blocks/card";
import { Loader } from "@plane/blocks/skeleton";
import { calculateTimeAgo, getFileURL } from "@plane/utils";
// components
import { ActivityMessage, IssueLink } from "@/components/core/activity";
// constants
import { USER_PROFILE_ACTIVITY } from "@plane/constants";
// helpers
// hooks
import { useUser, useUserProfile } from "@/hooks/store/user";
// services
import { useProfileUser } from "../profile-user-context";
import { UserService } from "@/services/user.service";

const userService = new UserService();

export const ProfileActivity = observer(function ProfileActivity() {
  const { workspaceSlug, userId } = useProfileUser();
  // store hooks
  const { data: currentUser } = useUser();
  const { calendarSystem } = useUserProfile();
  const { t } = useTranslation();

  const { data: userProfileActivity } = useSWR(
    workspaceSlug && userId ? USER_PROFILE_ACTIVITY(workspaceSlug.toString(), userId.toString(), {}) : null,
    workspaceSlug && userId
      ? () =>
          userService.getUserProfileActivity(workspaceSlug.toString(), userId.toString(), {
            per_page: 10,
          })
      : null
  );

  return (
    <div className="space-y-2">
      <h3 className="text-h6-medium">{t("profile.stats.recent_activity.title")}</h3>
      <Card className="rounded-xl border border-subtle-1 bg-layer-2">
        {!userProfileActivity ? (
          <Loader className="space-y-5">
            <Loader.Item height="40px" />
            <Loader.Item height="40px" />
            <Loader.Item height="40px" />
            <Loader.Item height="40px" />
            <Loader.Item height="40px" />
          </Loader>
        ) : Array.isArray(userProfileActivity.results) && userProfileActivity.results.length > 0 ? (
          <div className="space-y-5">
            {userProfileActivity.results.map((activity) => (
              <div key={activity.id} className="flex gap-3">
                <Avatar
                  alt={activity.actor_detail?.display_name}
                  tooltip={activity.actor_detail?.display_name}
                  src={getFileURL(activity.actor_detail?.avatar_url)}
                  size="sm"
                />
                <div className="flex min-h-6 min-w-0 flex-1 items-center break-words">
                  <p className="text-body-xs-regular text-secondary">
                    <span className="font-medium text-primary">
                      {currentUser?.id === activity.actor_detail?.id
                        ? t("common.you")
                        : activity.actor_detail?.display_name}{" "}
                    </span>
                    {activity.field ? (
                      <ActivityMessage activity={activity} showIssue />
                    ) : (
                      <span>
                        {t("profile.stats.recent_activity.created")} <IssueLink activity={activity} />
                      </span>
                    )}{" "}
                    <span className="text-caption-sm-regular whitespace-nowrap text-secondary">
                      {calculateTimeAgo(activity.created_at, calendarSystem)}
                    </span>
                  </p>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <EmptyStateCompact
            title={t("activity_empty_state.no_activity")}
            assetKey="activity"
            assetClassName="size-20"
          />
        )}
      </Card>
    </div>
  );
});
