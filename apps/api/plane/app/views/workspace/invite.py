# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import uuid
from datetime import datetime

import jwt

# Django imports
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.utils import timezone

# Third party modules
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

# Module imports
from plane.app.permissions import WorkSpaceAdminPermission
from plane.utils.access_policy import Capability
from plane.utils.project_roles import has_workspace_capability
from plane.app.serializers import (
    WorkSpaceMemberInviteSerializer,
    WorkSpaceMemberInvitePublicSerializer,
    WorkSpaceMemberSerializer,
)
from plane.app.views.base import BaseAPIView
from plane.bgtasks.workspace_invitation_task import workspace_invitation
from plane.billing.services.entitlements import invitation_join_rejection, seat_limit_rejection
from plane.db.models import User, Workspace, WorkspaceMember, WorkspaceMemberInvite, WorkspaceRole
from plane.utils.cache import invalidate_cache, invalidate_cache_directly
from plane.utils.host import base_host
from plane.utils.project_roles import default_manager_refusal, is_role_choice
from .. import BaseViewSet


def workspace_roles_are_valid(workspace, emails):
    """True when every role given on the invitations is a role of this workspace (or none is given)."""
    given = {str(email.get("workspace_role")) for email in emails if email.get("workspace_role")}
    if not given:
        return True
    try:
        wanted = {str(uuid.UUID(role_id)) for role_id in given}
    except (TypeError, ValueError):
        return False
    found = {
        str(role_id)
        for role_id in WorkspaceRole.objects.filter(workspace=workspace, id__in=wanted).values_list("id", flat=True)
    }
    return found == wanted


class WorkspaceInvitationsViewset(BaseViewSet):
    """Endpoint for creating, listing and  deleting workspaces"""

    serializer_class = WorkSpaceMemberInviteSerializer
    model = WorkspaceMemberInvite

    permission_classes = [WorkSpaceAdminPermission]

    def get_queryset(self):
        return self.filter_queryset(
            super()
            .get_queryset()
            .filter(workspace__slug=self.kwargs.get("slug"))
            .select_related("workspace", "workspace__owner", "created_by")
        )

    def create(self, request, slug):
        invite_workspace = Workspace.objects.filter(slug=slug).first()
        if invite_workspace is None or not has_workspace_capability(
            request.user, invite_workspace, Capability.WORKSPACE_INVITE
        ):
            return Response(
                {"error": "You don't have the required permissions."},
                status=status.HTTP_403_FORBIDDEN,
            )

        emails = request.data.get("emails", [])
        # Check if email is provided
        if not emails:
            return Response({"error": "Emails are required"}, status=status.HTTP_400_BAD_REQUEST)

        # check for role level of the requesting user
        requesting_user = WorkspaceMember.objects.get(workspace__slug=slug, member=request.user, is_active=True)

        # Check if any invited user has an higher role
        if len([email for email in emails if int(email.get("role", 5)) > requesting_user.role]):
            return Response(
                {"error": "You cannot invite a user with higher role"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Get the workspace object
        workspace = Workspace.objects.get(slug=slug)

        # The job role is optional, but when it is given it must be one of this workspace's roles.
        if not workspace_roles_are_valid(workspace, emails):
            return Response({"error": "Unknown workspace role"}, status=status.HTTP_400_BAD_REQUEST)

        for email in emails:
            if email.get("default_project_manager"):
                refusal = default_manager_refusal(workspace, email.get("role", 5), requesting_user.role)
                if refusal is not None:
                    return Response(refusal[0], status=refusal[1])

        # Check if user is already a member of workspace
        workspace_members = WorkspaceMember.objects.filter(
            workspace_id=workspace.id,
            member__email__in=[email.get("email") for email in emails],
            is_active=True,
        ).select_related("member", "member__avatar_asset")

        if workspace_members:
            return Response(
                {
                    "error": "Some users are already member of workspace",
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
                        # The job role is kept out of the token: it is stored on the invitation, and
                        # a UUID here would push the token past the 255 characters the column holds.
                        token=jwt.encode(
                            {
                                "email": {k: v for k, v in email.items() if k != "workspace_role"},
                                "timestamp": datetime.now().timestamp(),
                            },
                            settings.SECRET_KEY,
                            algorithm="HS256",
                        ),
                        role=email.get("role", 5),
                        workspace_role_id=email.get("workspace_role") or None,
                        default_project_manager=bool(email.get("default_project_manager")),
                        created_by=request.user,
                    )
                )
            except ValidationError:
                return Response(
                    {
                        "error": f"Invalid email - {email} provided a valid email address is required to send the invite"  # noqa: E501
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
        # A pending invitation already holds a seat, so only genuinely new
        # addresses consume capacity and the whole batch is checked at once.
        already_pending = set(
            WorkspaceMemberInvite.objects.filter(
                workspace=workspace,
                responded_at__isnull=True,
                email__in=[invitation.email for invitation in workspace_invitations],
            ).values_list("email", flat=True)
        )
        new_seats = len([invitation for invitation in workspace_invitations if invitation.email not in already_pending])

        rejection = seat_limit_rejection(workspace, additional=new_seats)
        if rejection is not None:
            return Response(rejection, status=status.HTTP_403_FORBIDDEN)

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
        # SECURITY: only the role choice is writable, capped at the requester's own role as in create().
        if not isinstance(request.data, dict) or not is_role_choice(request.data):
            return Response(
                {"error": "Only the role of an invitation can be updated"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        workspace_member_invite = WorkspaceMemberInvite.objects.get(pk=pk, workspace__slug=slug)
        serializer = WorkSpaceMemberInviteSerializer(workspace_member_invite, data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        requesting_user = WorkspaceMember.objects.get(workspace__slug=slug, member=request.user, is_active=True)
        if serializer.validated_data["role"] > requesting_user.role:
            return Response(
                {"error": "You cannot invite a user with higher role"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # choosing a role replaces the whole choice, so leaving the flag out clears it
        is_manager = request.data.get("default_project_manager") is True
        if is_manager:
            refusal = default_manager_refusal(
                workspace_member_invite.workspace, serializer.validated_data["role"], requesting_user.role
            )
            if refusal is not None:
                return Response(refusal[0], status=refusal[1])

        serializer.save(default_project_manager=is_manager)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def destroy(self, request, slug, pk):
        workspace_member_invite = WorkspaceMemberInvite.objects.get(pk=pk, workspace__slug=slug)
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
        workspace_invite = WorkspaceMemberInvite.objects.get(pk=pk, workspace__slug=slug)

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

        # The invitation itself already holds a seat, so accepting it does not
        # consume a new one, but the workspace may have filled up in between
        # the invite and this acceptance.
        rejection = seat_limit_rejection(workspace_invite.workspace, additional=0)
        if rejection is not None:
            return Response(rejection, status=status.HTTP_403_FORBIDDEN)

        # If already responded then return error
        if workspace_invite.responded_at is None:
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
                    if workspace_member is not None:
                        workspace_member.is_active = True
                        workspace_member.role = workspace_invite.role
                        workspace_member.workspace_role_id = workspace_invite.workspace_role_id
                        workspace_member.default_project_manager = workspace_invite.default_project_manager
                        workspace_member.save()
                    else:
                        # Create a Workspace
                        _ = WorkspaceMember.objects.create(
                            workspace=workspace_invite.workspace,
                            member=user,
                            role=workspace_invite.role,
                            workspace_role_id=workspace_invite.workspace_role_id,
                            default_project_manager=workspace_invite.default_project_manager,
                        )

                    # Set the user last_workspace_id to the accepted workspace
                    user.last_workspace_id = workspace_invite.workspace.id
                    user.save()

                    # Delete the invitation
                    workspace_invite.delete()

                return Response(
                    {"message": "Workspace Invitation Accepted"},
                    status=status.HTTP_200_OK,
                )

            # Workspace invitation rejected
            return Response(
                {"message": "Workspace Invitation was not accepted"},
                status=status.HTTP_200_OK,
            )

        return Response(
            {"error": "You have already responded to the invitation request"},
            status=status.HTTP_400_BAD_REQUEST,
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
        # invitations addressed to their own email.
        return super().list(request)

    @invalidate_cache(path="/api/workspaces/", user=False)
    @invalidate_cache(path="/api/users/me/workspaces/", multiple=True)
    def create(self, request):
        invitations = request.data.get("invitations", [])
        workspace_invitations = WorkspaceMemberInvite.objects.filter(
            pk__in=invitations, email=request.user.email
        ).order_by("-created_at")

        # the whole selection is refused when any of its workspaces has no seat left
        for invitation in workspace_invitations:
            rejection = invitation_join_rejection(invitation, request.user)
            if rejection is not None:
                return Response(rejection, status=status.HTTP_403_FORBIDDEN)

        # If the user is already a member of workspace and was deactivated then activate the user
        for invitation in workspace_invitations:
            invalidate_cache_directly(
                path=f"/api/workspaces/{invitation.workspace.slug}/members/",
                user=False,
                request=request,
                multiple=True,
            )
            # Update the WorkspaceMember for this specific invitation
            WorkspaceMember.objects.filter(workspace_id=invitation.workspace_id, member=request.user).update(
                is_active=True,
                role=invitation.role,
                default_project_manager=invitation.default_project_manager,
            )

        # Bulk create the user for all the workspaces
        WorkspaceMember.objects.bulk_create(
            [
                WorkspaceMember(
                    workspace=invitation.workspace,
                    member=request.user,
                    role=invitation.role,
                    default_project_manager=invitation.default_project_manager,
                    created_by=request.user,
                )
                for invitation in workspace_invitations
            ],
            ignore_conflicts=True,
        )

        # Delete joined workspace invites
        workspace_invitations.delete()

        return Response(status=status.HTTP_204_NO_CONTENT)
