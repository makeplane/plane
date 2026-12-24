/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import { Link } from "react-router";
// plane imports
import { Avatar } from "@makeplane/propel/components/avatar";
import { ROLE_DETAILS } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { Popover, PopoverContent, PopoverTrigger } from "@makeplane/propel/components/popover";
import { cn, getFileURL } from "@plane/utils";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useUser } from "@/hooks/store/user";

type Props = {
  id: string;
};

export const EditorUserMention = observer(function EditorUserMention(props: Props) {
  const { id } = props;
  // router
  const { projectId } = useParams();
  // params
  const { workspaceSlug } = useParams();
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { data: currentUser } = useUser();
  const {
    getUserDetails,
    project: { getProjectMemberDetails },
  } = useMember();
  // derived values
  const userDetails = getUserDetails(id);
  const roleDetails = projectId ? getProjectMemberDetails(id, projectId.toString())?.role : null;
  const profileLink = `/${workspaceSlug}/profile/${id}`;

  if (!userDetails) {
    return (
      <div className="not-prose inline rounded-sm bg-layer-1 px-1 py-0.5 text-tertiary no-underline">
        @suspended user
      </div>
    );
  }

  return (
    <div
      className={cn(
        "not-prose inline rounded-sm bg-accent-subtle-active px-1 py-0.5 text-accent-primary no-underline",
        {
          "bg-label-yellow-bg text-label-yellow-text": id === currentUser?.id,
        }
      )}
    >
      <Popover>
        <PopoverTrigger
          openOnHover
          delay={100}
          nativeButton={false}
          render={<Link to={profileLink}>@{userDetails?.display_name}</Link>}
        />
        <PopoverContent variant="rich" side="bottom" align="start" sideOffset={8}>
          <div className="flex items-center gap-3">
            <div className="grid size-10 flex-shrink-0 place-items-center">
              <Avatar
                alt={userDetails?.display_name}
                fallback={userDetails?.display_name?.[0]?.toUpperCase()}
                src={getFileURL(userDetails?.avatar_url ?? "")}
                size="xl"
              />
            </div>
            <div className="min-w-0 flex-1">
              <Link
                to={profileLink}
                className="not-prose block truncate text-body-xs-medium text-primary hover:underline"
              >
                {userDetails?.first_name} {userDetails?.last_name}
              </Link>
              {roleDetails && (
                <p className="truncate text-caption-sm-regular text-secondary">
                  {t(ROLE_DETAILS[roleDetails]?.i18n_title)}
                </p>
              )}
            </div>
          </div>
        </PopoverContent>
      </Popover>
    </div>
  );
});
