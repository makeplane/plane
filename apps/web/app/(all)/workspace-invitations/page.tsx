/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useRef, useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import useSWR from "swr";
import { validate as uuidValidate } from "uuid";
// plane imports
import { AnchorButton } from "@makeplane/propel/components/anchor-button";
import { Button } from "@makeplane/propel/components/button";
import { EmptyStateDetailed } from "@plane/blocks/empty-state";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
// components
import { LogoSpinner } from "@/components/common/logo-spinner";
// constants
import { WORKSPACE_INVITATION } from "@plane/constants";
import { SLUG_REGEX } from "@plane/utils";
// helpers
import { EPageTypes } from "@/helpers/authentication.helper";
// hooks
import { useWorkspace } from "@/hooks/store/use-workspace";
import { useUser, useUserProfile, useUserSettings } from "@/hooks/store/user";
import { useAppRouter } from "@/hooks/use-app-router";
// wrappers
import { AuthenticationWrapper } from "@/lib/wrappers/authentication-wrapper";
import { WorkspaceService } from "@/services/workspace.service";
// services

// service initialization
const workspaceService = new WorkspaceService();

function WorkspaceInvitationPage() {
  // router
  const router = useAppRouter();
  // query params
  const searchParams = useSearchParams();
  // Both go into API request paths, so accept only a UUID and a workspace slug.
  const rawInvitationId = searchParams.get("invitation_id");
  const rawSlug = searchParams.get("slug");
  const invitation_id = rawInvitationId && uuidValidate(rawInvitationId) ? rawInvitationId : null;
  const slug = rawSlug && SLUG_REGEX.test(rawSlug) ? rawSlug : null;
  const token = searchParams.get("token");
  // store hooks
  const { data: currentUser } = useUser();
  const { fetchUserProfile } = useUserProfile();
  const { fetchWorkspaces } = useWorkspace();
  const { fetchCurrentUserSettings } = useUserSettings();
  const { t } = useTranslation();

  const { data: invitationDetail, error } = useSWR(
    invitation_id && slug && WORKSPACE_INVITATION(invitation_id.toString()),
    invitation_id && slug
      ? () => workspaceService.getWorkspaceInvitation(slug.toString(), invitation_id.toString())
      : null
  );

  const isRespondingRef = useRef(false);
  const [acceptedInvitationId, setAcceptedInvitationId] = useState<string | null>(null);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const isAccepted = !!invitation_id && acceptedInvitationId === invitation_id;

  const showError = (err: unknown) => {
    const apiMessage = (err as { error?: unknown } | undefined)?.error;
    setToast({
      type: "error",
      title: t("error"),
      message: typeof apiMessage === "string" && apiMessage ? apiMessage : t("something_went_wrong_please_try_again"),
    });
  };

  const refreshAfterAccept = async () => {
    if (!invitationDetail || !slug) return;
    isRespondingRef.current = true;
    setIsRefreshing(true);
    try {
      void fetchCurrentUserSettings(true).catch((err: unknown) => {
        console.error(err);
      });
      const [, workspaces] = await Promise.all([fetchUserProfile(), fetchWorkspaces()]);
      const isWorkspaceVisible = workspaces?.some(
        (workspace) => workspace.id === invitationDetail.workspace.id || workspace.slug === slug
      );
      if (!isWorkspaceVisible) throw new Error("Accepted workspace is not visible yet");
      router.push(invitationDetail.email === currentUser?.email ? `/${slug}` : "/");
    } catch (err: unknown) {
      isRespondingRef.current = false;
      setIsRefreshing(false);
      console.error(err);
      showError(err);
    }
  };

  const handleAccept = () => {
    if (!invitationDetail || !slug || !invitation_id || isRespondingRef.current) return;
    if (isAccepted) {
      void refreshAfterAccept();
      return;
    }
    isRespondingRef.current = true;
    workspaceService
      .joinWorkspace(slug, invitation_id, {
        accepted: true,
        token: token,
      })
      .then(() => {
        setAcceptedInvitationId(invitation_id);
        return refreshAfterAccept();
      })
      .catch((err: unknown) => {
        isRespondingRef.current = false;
        console.error(err);
        showError(err);
      });
  };

  const handleReject = () => {
    if (!invitationDetail || !slug || !invitation_id || isRespondingRef.current || isAccepted) return;
    if (!token) {
      showError(undefined);
      return;
    }
    isRespondingRef.current = true;
    void workspaceService
      .joinWorkspace(slug, invitation_id, {
        accepted: false,
        token: token,
      })
      .then(() => router.push("/"))
      .catch((err: unknown) => {
        isRespondingRef.current = false;
        console.error(err);
        showError(err);
      });
  };

  return (
    <AuthenticationWrapper pageType={EPageTypes.PUBLIC}>
      <div className="flex h-full w-full flex-col items-center justify-center px-3">
        {invitationDetail && !invitationDetail.responded_at ? (
          error && !isAccepted ? (
            <EmptyStateDetailed
              align="center"
              assetKey="invalid-link"
              assetClassName="size-40"
              title="INVITATION NOT FOUND"
            />
          ) : (
            <EmptyStateDetailed
              align="center"
              assetKey="inbox"
              title={`You have been invited to ${invitationDetail.workspace.name}`}
              description="Your workspace is where you'll create projects, collaborate on your work items, and organize different streams of work in your Plane account."
              actions={
                isAccepted
                  ? [
                      {
                        label: t("common.continue"),
                        variant: "primary",
                        onClick: handleAccept,
                        loading: isRefreshing,
                        disabled: isRefreshing,
                      },
                    ]
                  : [
                      { label: "Accept", variant: "primary", onClick: handleAccept },
                      { label: "Ignore", variant: "secondary", onClick: handleReject },
                    ]
              }
            />
          )
        ) : error || invitationDetail?.responded_at || !invitation_id || !slug ? (
          invitationDetail?.accepted ? (
            <EmptyStateDetailed
              align="center"
              assetKey="project"
              title={`You are already a member of ${invitationDetail.workspace.name}`}
              description="Your workspace is where you'll create projects, collaborate on your work items, and organize different streams of work in your Plane account."
              customButton={
                <Button
                  variant="primary"
                  size="lg"
                  stretch="auto"
                  label="Continue to home"
                  nativeButton={false}
                  render={<Link href="/" />}
                />
              }
            />
          ) : (
            <EmptyStateDetailed
              align="center"
              assetKey="invalid-link"
              title="This invitation link is not active anymore."
              description="Your workspace is where you'll create projects, collaborate on your work items, and organize different streams of work in your Plane account."
              customButton={
                <div className="flex flex-col items-center gap-4">
                  <Button
                    variant="primary"
                    size="lg"
                    stretch="auto"
                    label={!currentUser ? "Sign in to continue" : "Continue to home"}
                    nativeButton={false}
                    render={<Link href="/" />}
                  />
                  <div className="flex flex-wrap items-center justify-center gap-x-4 gap-y-2">
                    <AnchorButton
                      variant="secondary"
                      size="md"
                      href="https://github.com/makeplane"
                      external
                      label="Star us on GitHub"
                    />
                    <AnchorButton
                      variant="secondary"
                      size="md"
                      href="https://forum.plane.so"
                      external
                      label="Join our community of active creators"
                    />
                    <AnchorButton
                      variant="secondary"
                      size="md"
                      render={<Link href="/" />}
                      label="Or start from an empty project"
                    />
                  </div>
                </div>
              }
            />
          )
        ) : (
          <div className="flex h-full w-full items-center justify-center">
            <LogoSpinner />
          </div>
        )}
      </div>
    </AuthenticationWrapper>
  );
}

export default observer(WorkspaceInvitationPage);
