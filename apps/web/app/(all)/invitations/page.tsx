/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";

import useSWR, { mutate } from "swr";
import { TickCircleOutline } from "@makeplane/propel/icons";
// plane imports
import { ROLE_DETAILS } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
// types
import { Button } from "@makeplane/propel/components/button";
import { WorkspaceAvatar } from "@makeplane/propel/components/workspace-avatar";
import { EmptyStateDetailed } from "@plane/blocks/empty-state";
import { PlaneLogo } from "@plane/blocks/icons";
import { setToast } from "@plane/blocks/toast";
import type { IWorkspaceMemberInvitation } from "@plane/types";
import { getFileURL, truncateText } from "@plane/utils";
// components
import { USER_WORKSPACES_LIST } from "@plane/constants";
// hooks
import { useWorkspace } from "@/hooks/store/use-workspace";
import { useUser, useUserProfile } from "@/hooks/store/user";
import { useAppRouter } from "@/hooks/use-app-router";
// services
import { AuthenticationWrapper } from "@/lib/wrappers/authentication-wrapper";
// plane web services
import { WorkspaceService } from "@/services/workspace.service";

const workspaceService = new WorkspaceService();

function UserInvitationsPage() {
  // states
  const [invitationsRespond, setInvitationsRespond] = useState<string[]>([]);
  const [isJoiningWorkspaces, setIsJoiningWorkspaces] = useState(false);
  // router
  const router = useAppRouter();
  // store hooks
  const { t } = useTranslation();
  const { data: currentUser } = useUser();
  const { updateUserProfile } = useUserProfile();

  const { fetchWorkspaces } = useWorkspace();

  const { data: invitations } = useSWR("USER_WORKSPACE_INVITATIONS", () => workspaceService.userWorkspaceInvitations());

  const redirectWorkspaceSlug =
    // currentUserSettings?.workspace?.last_workspace_slug ||
    // currentUserSettings?.workspace?.fallback_workspace_slug ||
    "";

  const handleInvitation = (workspace_invitation: IWorkspaceMemberInvitation, action: "accepted" | "withdraw") => {
    if (action === "accepted") {
      setInvitationsRespond((prevData) => [...prevData, workspace_invitation.id]);
    } else if (action === "withdraw") {
      setInvitationsRespond((prevData) => prevData.filter((item: string) => item !== workspace_invitation.id));
    }
  };

  const submitInvitations = () => {
    if (invitationsRespond.length === 0) {
      setToast({
        type: "error",
        title: t("error"),
        message: t("please_select_at_least_one_invitation"),
      });
      return;
    }

    setIsJoiningWorkspaces(true);

    workspaceService
      .joinWorkspaces({ invitations: invitationsRespond })
      .then(() => {
        mutate(USER_WORKSPACES_LIST);
        const firstInviteId = invitationsRespond[0];
        const redirectWorkspace = invitations?.find((i) => i.id === firstInviteId)?.workspace;
        updateUserProfile({ last_workspace_id: redirectWorkspace?.id })
          .then(() => {
            setIsJoiningWorkspaces(false);
            fetchWorkspaces().then(() => {
              router.push(`/${redirectWorkspace?.slug}`);
            });
          })
          .catch(() => {
            setToast({
              type: "error",
              title: t("error"),
              message: t("something_went_wrong_please_try_again"),
            });
            setIsJoiningWorkspaces(false);
          });
      })
      .catch((_err) => {
        setToast({
          type: "error",
          title: t("error"),
          message: t("something_went_wrong_please_try_again"),
        });
        setIsJoiningWorkspaces(false);
      });
  };

  return (
    <AuthenticationWrapper>
      <div className="flex h-full flex-col gap-y-2 overflow-hidden sm:flex-row sm:gap-y-0">
        <div className="relative h-1/6 flex-shrink-0 sm:w-2/12 md:w-3/12 lg:w-1/5">
          <div className="absolute top-1/2 left-0 h-[0.5px] w-full -translate-y-1/2 border-b-[0.5px] border-subtle sm:top-0 sm:left-1/2 sm:h-screen sm:w-[0.5px] sm:-translate-x-1/2 sm:translate-y-0 sm:border-r-[0.5px] md:left-1/3" />
          <Link
            href="/"
            // i18n-ignore: product name, matches the logo text
            aria-label="Plane"
            className="absolute top-1/2 left-5 z-10 grid -translate-y-1/2 place-items-center px-3 sm:top-12 sm:left-1/2 sm:-translate-x-[15px] sm:translate-y-0 sm:px-0 sm:py-5 md:left-1/3"
          >
            <PlaneLogo className="h-9 w-auto text-primary" />
          </Link>
          <div className="absolute top-1/4 right-4 -translate-y-1/2 text-body-xs-regular text-primary sm:fixed sm:top-12 sm:right-16 sm:translate-y-0 sm:py-5">
            {currentUser?.email}
          </div>
        </div>
        {invitations ? (
          invitations.length > 0 ? (
            <div className="relative flex h-full justify-center px-8 pb-8 sm:w-10/12 sm:items-center sm:justify-start sm:p-0 sm:pr-[8.33%] md:w-9/12 lg:w-4/5">
              <div className="w-full space-y-10">
                <h5 className="text-h6-regular">{t("we_see_that_someone_has_invited_you_to_join_a_workspace")}</h5>
                <h4 className="text-h4-semibold">{t("join_a_workspace")}</h4>
                <div className="max-h-[37vh] space-y-4 overflow-y-auto md:w-3/5">
                  {invitations.map((invitation) => {
                    const isSelected = invitationsRespond.includes(invitation.id);

                    return (
                      <button
                        key={invitation.id}
                        type="button"
                        className={`flex w-full cursor-pointer items-center gap-2 rounded-sm border px-3.5 py-5 text-left ${
                          isSelected ? "border-accent-strong" : "border-subtle hover:bg-layer-1"
                        }`}
                        aria-pressed={isSelected}
                        onClick={() => handleInvitation(invitation, isSelected ? "withdraw" : "accepted")}
                      >
                        <span className="flex-shrink-0">
                          <WorkspaceAvatar
                            size="xl"
                            src={getFileURL(invitation.workspace.logo_url ?? "")}
                            alt={invitation.workspace.name}
                            aria-hidden
                          />
                        </span>
                        <span className="block min-w-0 flex-1">
                          <span className="block text-body-xs-medium">
                            {truncateText(invitation.workspace.name, 30)}
                          </span>
                          <span className="block text-caption-sm-regular text-secondary capitalize">
                            {t(ROLE_DETAILS[invitation.role]?.i18n_title)}
                          </span>
                        </span>
                        <span className={`flex-shrink-0 ${isSelected ? "text-accent-primary" : "text-secondary"}`}>
                          <TickCircleOutline className="h-5 w-5" />
                        </span>
                      </button>
                    );
                  })}
                </div>
                <div className="flex items-center gap-3">
                  <Button
                    variant="primary"
                    type="submit"
                    size="md"
                    stretch="auto"
                    label={t("accept_and_join")}
                    onClick={submitInvitations}
                    disabled={isJoiningWorkspaces || invitationsRespond.length === 0}
                    loading={isJoiningWorkspaces}
                  />
                  <Button
                    variant="secondary"
                    size="md"
                    stretch="auto"
                    nativeButton={false}
                    render={<Link href={`/${redirectWorkspaceSlug}`} />}
                    label={t("go_home")}
                  />
                </div>
              </div>
            </div>
          ) : (
            <div className="fixed top-0 left-0 grid h-full w-full place-items-center">
              <EmptyStateDetailed
                align="center"
                assetKey="inbox"
                assetClassName="size-40"
                title={t("no_pending_invites")}
                description={t("you_can_see_here_if_someone_invites_you_to_a_workspace")}
                actions={[{ label: t("back_to_home"), variant: "primary", onClick: () => router.push("/") }]}
              />
            </div>
          )
        ) : null}
      </div>
    </AuthenticationWrapper>
  );
}

export default observer(UserInvitationsPage);
