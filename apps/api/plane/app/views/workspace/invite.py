# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
from datetime import datetime

import jwt

# Django imports
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone

# Third party modules
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, WorkSpaceAdminPermission
from plane.app.serializers import (
    WorkSpaceMemberInviteSerializer,
    WorkSpaceMemberInvitePublicSerializer,
    WorkSpaceMemberSerializer,
)
from plane.app.views.base import BaseAPIView
from plane.authentication.utils.workspace_project_join import can_claim_invites_by_email
from plane.bgtasks.deletion_task import soft_delete_related_objects
from plane.bgtasks.workspace_invitation_task import workspace_invitation
from plane.db.models import Profile, User, Workspace, WorkspaceMember, WorkspaceMemberInvite
from plane.throttles.invite import WorkspaceInviteUserRateThrottle
from plane.utils.cache import invalidate_cache, invalidate_cache_directly
from plane.utils.error_codes import ERROR_CODES
from plane.utils.host import base_host
from .. import BaseViewSet

MAX_INVITES_PER_REQUEST = 50


class WorkspaceInvitationsViewset(BaseViewSet):
    """Endpoint for creating, listing and  deleting workspaces"""

    serializer_class = WorkSpaceMemberInviteSerializer
    model = WorkspaceMemberInvite

    permission_classes = [WorkSpaceAdminPermission]
    throttle_classes = [WorkspaceInviteUserRateThrottle]

    def get_queryset(self):
        return self.filter_queryset(
            super()
            .get_queryset()
            .filter(workspace__slug=self.kwargs.get("slug"))
            .select_related("workspace", "workspace__owner", "created_by")
        )

    def get_serializer_class(self):
        # Only admins get the invite token and link; members still see email and role.
        is_admin = WorkspaceMember.objects.filter(
            workspace__slug=self.kwargs.get("slug"), member=self.request.user, role=ROLE.ADMIN.value, is_active=True
        ).exists()
        return WorkSpaceMemberInviteSerializer if is_admin else WorkSpaceMemberInvitePublicSerializer

    def create(self, request, slug):
        emails = request.data.get("emails", [])
        # Check if email is provided
        if not emails:
            return Response({"error": "Emails are required"}, status=status.HTTP_400_BAD_REQUEST)

        # Each entry is an object with an email and, optionally, an integer role
        if not isinstance(emails, list) or not all(
            isinstance(email, dict) and isinstance(email.get("email"), str) and str(email.get("role", 5)).isdecimal()
            for email in emails
        ):
            return Response(
                {"error": "Emails must be a list of objects with an email and a role"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if len(emails) > MAX_INVITES_PER_REQUEST:
            return Response(
                {
                    "error": f"You can invite at most {MAX_INVITES_PER_REQUEST} people at a time",
                    "error_code": ERROR_CODES["INVITE_LIMIT_EXCEEDED"],
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # check for role level of the requesting user
        requesting_user = WorkspaceMember.objects.get(workspace__slug=slug, member=request.user, is_active=True)

        # Check if any invited user has an higher role
        if len([email for email in emails if int(email.get("role", 5)) > requesting_user.role]):
            return Response(
                {
                    "error": "You cannot invite a user with higher role",
                    "error_code": ERROR_CODES["INVITE_ROLE_TOO_HIGH"],
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Get the workspace object
        workspace = Workspace.objects.get(slug=slug)

        # Check if user is already a member of workspace; user emails are stored lowercased
        workspace_members = WorkspaceMember.objects.filter(
            workspace_id=workspace.id,
            member__email__in=[email.get("email").strip().lower() for email in emails],
            is_active=True,
        ).select_related("member", "member__avatar_asset")

        if workspace_members:
            return Response(
                {
                    "error": "Some users are already member of workspace",
                    "error_code": ERROR_CODES["INVITE_ALREADY_MEMBER"],
                    "workspace_users": WorkSpaceMemberSerializer(workspace_members, many=True).data,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        workspace_invitations = []
        for email in emails:
            try:
                validate_email(email.get("email"))
                workspace_invitations.append(
                    WorkspaceMemberInvite(
                        email=email.get("email").strip().lower(),
                        workspace_id=workspace.id,
                        token=jwt.encode(
                            {"email": email, "timestamp": datetime.now().timestamp()},
                            settings.SECRET_KEY,
                            algorithm="HS256",
                        ),
                        role=email.get("role", 5),
                        created_by=request.user,
                    )
                )
            except ValidationError:
                return Response(
                    {
                        "error": f"Invalid email - {email} provided a valid email address is required to send the invite",  # noqa: E501
                        "error_code": ERROR_CODES["INVITE_INVALID_EMAIL"],
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
        # Create workspace member invite
        workspace_invitations = WorkspaceMemberInvite.objects.bulk_create(
            workspace_invitations, batch_size=10, ignore_conflicts=True
        )

        current_site = base_host(request=request, is_app=True)

        # Send invitations
        for invitation in workspace_invitations:
            workspace_invitation.delay(
                invitation.email,
                workspace.id,
                invitation.token,
                current_site,
                request.user.email,
            )

        return Response({"message": "Emails sent successfully"}, status=status.HTTP_200_OK)

    def partial_update(self, request, slug, pk):
        # SECURITY: only ``role`` is writable; both the current and the new role are capped at the requester's own role.
        if not isinstance(request.data, dict) or set(request.data) != {"role"}:
            return Response(
                {"error": "Only the role of an invitation can be updated"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            # Lock only the invitation row and update only its role so a concurrent
            # acceptance cannot be undone by a stale full-row serializer save.
            workspace_member_invite = WorkspaceMemberInvite.objects.select_for_update().get(pk=pk)
            if workspace_member_invite.workspace.slug != slug:
                return Response(
                    {"error": "The required object does not exist."},
                    status=status.HTTP_404_NOT_FOUND,
                )

            serializer = WorkSpaceMemberInviteSerializer(workspace_member_invite, data=request.data, partial=True)
            if not serializer.is_valid():
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

            requesting_user = WorkspaceMember.objects.get(workspace__slug=slug, member=request.user, is_active=True)
            if max(serializer.validated_data["role"], workspace_member_invite.role) > requesting_user.role:
                return Response(
                    {"error": "You cannot invite a user with higher role"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            workspace_member_invite.role = serializer.validated_data["role"]
            workspace_member_invite.save(update_fields=["role", "updated_by", "updated_at"])
            return Response(self.get_serializer(workspace_member_invite).data, status=status.HTTP_200_OK)

    def destroy(self, request, slug, pk):
        workspace_member_invite = WorkspaceMemberInvite.objects.get(pk=pk, workspace__slug=slug)
        requesting_user = WorkspaceMember.objects.get(workspace__slug=slug, member=request.user, is_active=True)
        if workspace_member_invite.role > requesting_user.role:
            return Response(
                {"error": "You cannot remove an invitation with a role higher than yours"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        workspace_member_invite.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class WorkspaceJoinEndpoint(BaseAPIView):
    permission_classes = [AllowAny]
    """Invitation response endpoint the user can respond to the invitation"""

    @invalidate_cache(path="/api/workspaces/", user=False)
    @invalidate_cache(path="/api/users/me/workspaces/", multiple=True)
    @invalidate_cache(
        path="/api/workspaces/:slug/members/",
        user=False,
        multiple=True,
        url_params=True,
    )
    @invalidate_cache(path="/api/users/me/settings/", multiple=True)
    def post(self, request, slug, pk):
        # Serialize acceptance writes so failures roll back the invite response and
        # concurrent onboarding updates are not overwritten.
        with transaction.atomic():
            # Lock only the invitation row; joining workspace__slug here would also lock the workspace row.
            workspace_invite = WorkspaceMemberInvite.objects.select_for_update().get(pk=pk)
            if workspace_invite.workspace.slug != slug:
                return Response(
                    {"error": "The required object does not exist."},
                    status=status.HTTP_404_NOT_FOUND,
                )

            token = request.data.get("token", "")

            # Validate the token to verify the user received the invitation email
            if not token or workspace_invite.token != token:
                return Response(
                    {"error": "You do not have permission to join the workspace"},
                    status=status.HTTP_403_FORBIDDEN,
                )

            # Require an authenticated session — the accepting user must be the
            # person who was invited.  Without this check an attacker who registers
            # with the invited address (email-squat) and obtains the token via the
            # GET endpoint can steal the workspace membership (GHSA-4vj8-p63v-8p24).
            if not request.user.is_authenticated:
                return Response(
                    {"error": "Authentication required to accept workspace invitation"},
                    status=status.HTTP_401_UNAUTHORIZED,
                )
            if request.user.email.lower() != workspace_invite.email.lower():
                return Response(
                    {"error": "You do not have permission to accept this invitation"},
                    status=status.HTTP_403_FORBIDDEN,
                )

            if workspace_invite.responded_at is not None:
                return Response(
                    {"error": "You have already responded to the invitation request"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            workspace_invite.accepted = request.data.get("accepted", False)
            workspace_invite.responded_at = timezone.now()
            workspace_invite.save()

            if workspace_invite.accepted:
                # Check if the user created account after invitation
                user = User.objects.filter(email=workspace_invite.email).first()

                # If the user is present then create the workspace member
                if user is not None:
                    # Check if the user was already a member of workspace then activate the user
                    workspace_member = WorkspaceMember.objects.filter(
                        workspace=workspace_invite.workspace, member=user
                    ).first()
                    if workspace_member is None:
                        # Create a Workspace
                        _ = WorkspaceMember.objects.create(
                            workspace=workspace_invite.workspace,
                            member=user,
                            role=workspace_invite.role,
                        )
                    elif not workspace_member.is_active:
                        # The role of an active membership is left as it is
                        workspace_member.is_active = True
                        workspace_member.role = workspace_invite.role
                        workspace_member.save()

                    # Persist the accepted workspace and join step on the profile. New users
                    # joining through a direct invite link otherwise stay stuck in onboarding.
                    profile, _ = Profile.objects.select_for_update().get_or_create(user=user)
                    profile.last_workspace_id = workspace_invite.workspace.id
                    onboarding_step = dict(profile.onboarding_step) if isinstance(profile.onboarding_step, dict) else {}
                    onboarding_step["workspace_join"] = True
                    profile.onboarding_step = onboarding_step
                    if onboarding_step.get("profile_complete"):
                        profile.is_onboarded = True
                    profile.save(update_fields=["last_workspace_id", "onboarding_step", "is_onboarded", "updated_at"])

                    # Soft delete the invitation locally and publish cleanup only after commit.
                    workspace_invite.deleted_at = timezone.now()
                    workspace_invite.save(update_fields=["deleted_at", "updated_at"])
                    invite_app_label = workspace_invite._meta.app_label
                    invite_model_name = workspace_invite._meta.model_name
                    invite_pk = workspace_invite.pk

                    def _dispatch_soft_delete():
                        soft_delete_related_objects.delay(invite_app_label, invite_model_name, invite_pk)

                    transaction.on_commit(_dispatch_soft_delete, robust=True)

                return Response(
                    {"message": "Workspace Invitation Accepted"},
                    status=status.HTTP_200_OK,
                )

            # Workspace invitation rejected
            return Response(
                {"message": "Workspace Invitation was not accepted"},
                status=status.HTTP_200_OK,
            )

    def get(self, request, slug, pk):
        workspace_invitation = WorkspaceMemberInvite.objects.get(workspace__slug=slug, pk=pk)
        # Use the public serializer that omits the token and invite_link fields so
        # that an unauthenticated caller cannot retrieve the acceptance token
        # (GHSA-86mg-259g-pwgg / GHSA-gf48-p6jp-cwc4).
        serializer = WorkSpaceMemberInvitePublicSerializer(workspace_invitation)
        return Response(serializer.data, status=status.HTTP_200_OK)


class UserWorkspaceInvitationsViewSet(BaseViewSet):
    serializer_class = WorkSpaceMemberInviteSerializer
    model = WorkspaceMemberInvite

    def get_queryset(self):
        return self.filter_queryset(
            super().get_queryset().filter(email=self.request.user.email).select_related("workspace")
        )

    def list(self, request):
        # Self-service route with no `slug`, so the role decorators do not
        # apply. Authorization is the `email=request.user.email` filter in
        # get_queryset() above, as for create() below: callers see only
        # invitations addressed to their own email. Neither action asks for
        # the emailed invite token, so both require a verified email.
        if not can_claim_invites_by_email(request.user):
            return Response([], status=status.HTTP_200_OK)
        return super().list(request)

    @invalidate_cache(path="/api/workspaces/", user=False)
    @invalidate_cache(path="/api/users/me/workspaces/", multiple=True)
    def create(self, request):
        if not can_claim_invites_by_email(request.user):
            return Response(
                {"error": "Verify your email to accept workspace invitations"},
                status=status.HTTP_403_FORBIDDEN,
            )

        invitations = request.data.get("invitations", [])
        workspace_invitations = WorkspaceMemberInvite.objects.filter(
            pk__in=invitations, email=request.user.email
        ).order_by("-created_at")

        # If the user is already a member of workspace and was deactivated then activate the user
        for invitation in workspace_invitations:
            invalidate_cache_directly(
                path=f"/api/workspaces/{invitation.workspace.slug}/members/",
                user=False,
                request=request,
                multiple=True,
            )
            # Reactivate with the invitation's role; the role of an active membership is left as it is
            WorkspaceMember.objects.filter(
                workspace_id=invitation.workspace_id, member=request.user, is_active=False
            ).update(is_active=True, role=invitation.role)

        # Bulk create the user for all the workspaces
        WorkspaceMember.objects.bulk_create(
            [
                WorkspaceMember(
                    workspace=invitation.workspace,
                    member=request.user,
                    role=invitation.role,
                    created_by=request.user,
                )
                for invitation in workspace_invitations
            ],
            ignore_conflicts=True,
        )

        # Delete joined workspace invites
        workspace_invitations.delete()

        return Response(status=status.HTTP_204_NO_CONTENT)
