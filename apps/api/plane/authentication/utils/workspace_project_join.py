# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Module imports
from plane.billing.services.entitlements import invitation_join_rejection
from plane.db.models import (
    ProjectMember,
    ProjectMemberInvite,
    WorkspaceMember,
    WorkspaceMemberInvite,
)
from plane.utils.cache import invalidate_cache_directly


def process_workspace_project_invitations(user):
    """This function takes in User and adds him to all workspace and projects that the user has accepted invited of"""

    # Check if user has any accepted invites for workspace and add them to workspace.
    # An invitation to a workspace with no free seat is kept for later.
    workspace_member_invites = []
    for invite in WorkspaceMemberInvite.objects.filter(email=user.email, accepted=True):
        if invitation_join_rejection(invite, user) is not None:
            continue
        # one at a time, so the next seat check counts this member
        WorkspaceMember.objects.bulk_create(
            [
                WorkspaceMember(
                    workspace_id=invite.workspace_id,
                    member=user,
                    role=invite.role,
                    workspace_role_id=invite.workspace_role_id,
                    default_project_manager=invite.default_project_manager,
                )
            ],
            ignore_conflicts=True,
        )
        workspace_member_invites.append(invite)

    for workspace_member_invite in workspace_member_invites:
        invalidate_cache_directly(
            path=f"/api/workspaces/{str(workspace_member_invite.workspace.slug)}/members/",
            url_params=False,
            user=False,
            multiple=True,
        )

    # Check if user has any project invites
    project_member_invites = []
    for invite in ProjectMemberInvite.objects.filter(email=user.email, accepted=True):
        if invitation_join_rejection(invite, user) is not None:
            continue
        # Add user to workspace
        WorkspaceMember.objects.bulk_create(
            [
                WorkspaceMember(
                    workspace_id=invite.workspace_id,
                    role=(invite.role if invite.role in [5, 15, 18] else 15),
                    member=user,
                    created_by_id=invite.created_by_id,
                )
            ],
            ignore_conflicts=True,
        )
        project_member_invites.append(invite)

    # Now add the users to project
    ProjectMember.objects.bulk_create(
        [
            ProjectMember(
                workspace_id=project_member_invite.workspace_id,
                role=(project_member_invite.role if project_member_invite.role in [5, 15, 18] else 15),
                member=user,
                created_by_id=project_member_invite.created_by_id,
            )
            for project_member_invite in project_member_invites
        ],
        ignore_conflicts=True,
    )

    # Delete the invites that were used
    WorkspaceMemberInvite.objects.filter(pk__in=[invite.pk for invite in workspace_member_invites]).delete()
    ProjectMemberInvite.objects.filter(pk__in=[invite.pk for invite in project_member_invites]).delete()
