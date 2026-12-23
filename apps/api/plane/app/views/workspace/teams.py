# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import uuid

# Django imports
from django.db import IntegrityError

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from ..base import BaseAPIView
from plane.app.permissions import ROLE, allow_permission
from plane.billing.services.entitlements import teams_rejection
from plane.db.models import Team, TeamMember, Workspace, WorkspaceMember, WorkspaceRole
from plane.utils.access_policy import Capability

READ_ROLES = [ROLE.ADMIN, ROLE.MEMBER]
TITLE_MAX_LENGTH = 255


def _role_row(role):
    return {"id": str(role.id), "title": role.title, "description": role.description}


def _member_row(assignment):
    role = assignment.role
    return {
        "member_id": str(assignment.member_id),
        "role_id": str(role.id) if role else None,
        "role_title": role.title if role else None,
    }


def _team_row(team):
    assignments = TeamMember.objects.filter(team=team).select_related("role").order_by("created_at")
    return {
        "id": str(team.id),
        "name": team.name,
        "description": team.description,
        "members": [_member_row(assignment) for assignment in assignments],
    }


def _text(value, max_length):
    """A stripped string within the limit, or None when the value is not usable."""
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    if not cleaned or len(cleaned) > max_length:
        return None
    return cleaned


def _description(value):
    """An optional description: a string, empty when missing."""
    return value.strip() if isinstance(value, str) else ""


def _parse_members(workspace, raw):
    """
    Turn the members payload into (member_id, role) pairs.

    Each entry is {"member_id": ..., "role_id": ... or null}. Every member must be an active member
    of the workspace, each member may appear once, and every role must belong to the workspace.
    Returns (pairs, None) on success or (None, message) when the payload is not usable.
    """
    if not isinstance(raw, list):
        return None, "members must be a list"
    entries = []
    try:
        for item in raw:
            if not isinstance(item, dict):
                return None, "each member must be an object with member_id"
            entries.append((uuid.UUID(str(item.get("member_id"))), item.get("role_id")))
    except (ValueError, TypeError):
        return None, "member_id must be a valid id"

    member_ids = [member_id for member_id, _ in entries]
    if len(set(member_ids)) != len(member_ids):
        return None, "a member can only appear once"
    found = set(
        WorkspaceMember.objects.filter(
            workspace=workspace,
            member_id__in=member_ids,
            is_active=True,
        ).values_list("member_id", flat=True)
    )
    if found != set(member_ids):
        return None, "members must be members of this workspace"

    role_ids = set()
    for _, raw_role in entries:
        if raw_role in (None, ""):
            continue
        try:
            role_ids.add(uuid.UUID(str(raw_role)))
        except ValueError:
            return None, "role_id must be a valid id"
    roles = {role.id: role for role in WorkspaceRole.objects.filter(workspace=workspace, id__in=role_ids)}
    if len(roles) != len(role_ids):
        return None, "roles must belong to this workspace"

    pairs = []
    for member_id, raw_role in entries:
        role = None if raw_role in (None, "") else roles[uuid.UUID(str(raw_role))]
        pairs.append((member_id, role))
    return pairs, None


class WorkspaceRoleEndpoint(BaseAPIView):
    """The roles of a workspace. Anyone who can see the workspace reads them; admins define them."""

    @allow_permission(READ_ROLES, level="WORKSPACE")
    def get(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        rejection = teams_rejection(workspace)
        if rejection is not None:
            return Response(rejection, status=status.HTTP_403_FORBIDDEN)
        roles = WorkspaceRole.objects.filter(workspace=workspace).order_by("created_at")
        return Response([_role_row(role) for role in roles], status=status.HTTP_200_OK)

    @allow_permission(capability=Capability.TEAM_MANAGE, level="WORKSPACE")
    def post(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        rejection = teams_rejection(workspace)
        if rejection is not None:
            return Response(rejection, status=status.HTTP_403_FORBIDDEN)
        title = _text(request.data.get("title"), TITLE_MAX_LENGTH)
        if title is None:
            return Response({"error": "title is required"}, status=status.HTTP_400_BAD_REQUEST)
        try:
            role = WorkspaceRole.objects.create(
                workspace=workspace,
                title=title,
                description=_description(request.data.get("description")),
            )
        except IntegrityError:
            return Response({"error": "A role with this title already exists"}, status=status.HTTP_400_BAD_REQUEST)
        return Response(_role_row(role), status=status.HTTP_201_CREATED)


class WorkspaceRoleDetailEndpoint(BaseAPIView):
    @allow_permission(capability=Capability.TEAM_MANAGE, level="WORKSPACE")
    def patch(self, request, slug, role_id):
        workspace = Workspace.objects.get(slug=slug)
        rejection = teams_rejection(workspace)
        if rejection is not None:
            return Response(rejection, status=status.HTTP_403_FORBIDDEN)
        role = WorkspaceRole.objects.filter(workspace=workspace, id=role_id).first()
        if role is None:
            return Response({"error": "Role not found"}, status=status.HTTP_404_NOT_FOUND)
        if "title" in request.data:
            title = _text(request.data.get("title"), TITLE_MAX_LENGTH)
            if title is None:
                return Response({"error": "title is required"}, status=status.HTTP_400_BAD_REQUEST)
            role.title = title
        if "description" in request.data:
            role.description = _description(request.data.get("description"))
        try:
            role.save()
        except IntegrityError:
            return Response({"error": "A role with this title already exists"}, status=status.HTTP_400_BAD_REQUEST)
        return Response(_role_row(role), status=status.HTTP_200_OK)

    @allow_permission(capability=Capability.TEAM_MANAGE, level="WORKSPACE")
    def delete(self, request, slug, role_id):
        workspace = Workspace.objects.get(slug=slug)
        rejection = teams_rejection(workspace)
        if rejection is not None:
            return Response(rejection, status=status.HTTP_403_FORBIDDEN)
        role = WorkspaceRole.objects.filter(workspace=workspace, id=role_id).first()
        if role is None:
            return Response({"error": "Role not found"}, status=status.HTTP_404_NOT_FOUND)
        # Members who had this role keep their place in the team, without a role.
        TeamMember.objects.filter(role=role).update(role=None)
        role.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class WorkspaceTeamEndpoint(BaseAPIView):
    """The teams of a workspace. Each team is built from the workspace's own members, each with a role."""

    @allow_permission(READ_ROLES, level="WORKSPACE")
    def get(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        rejection = teams_rejection(workspace)
        if rejection is not None:
            return Response(rejection, status=status.HTTP_403_FORBIDDEN)
        teams = Team.objects.filter(workspace=workspace).order_by("created_at")
        return Response([_team_row(team) for team in teams], status=status.HTTP_200_OK)

    @allow_permission(capability=Capability.TEAM_MANAGE, level="WORKSPACE")
    def post(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        rejection = teams_rejection(workspace)
        if rejection is not None:
            return Response(rejection, status=status.HTTP_403_FORBIDDEN)
        name = _text(request.data.get("name"), TITLE_MAX_LENGTH)
        if name is None:
            return Response({"error": "name is required"}, status=status.HTTP_400_BAD_REQUEST)
        pairs, error = _parse_members(workspace, request.data.get("members", []))
        if error is not None:
            return Response({"error": error}, status=status.HTTP_400_BAD_REQUEST)
        try:
            team = Team.objects.create(
                workspace=workspace,
                name=name,
                description=_description(request.data.get("description")),
            )
        except IntegrityError:
            return Response({"error": "A team with this name already exists"}, status=status.HTTP_400_BAD_REQUEST)
        TeamMember.objects.bulk_create(
            [TeamMember(team=team, member_id=member_id, role=role) for member_id, role in pairs]
        )
        return Response(_team_row(team), status=status.HTTP_201_CREATED)


class WorkspaceTeamDetailEndpoint(BaseAPIView):
    @allow_permission(capability=Capability.TEAM_MANAGE, level="WORKSPACE")
    def patch(self, request, slug, team_id):
        workspace = Workspace.objects.get(slug=slug)
        rejection = teams_rejection(workspace)
        if rejection is not None:
            return Response(rejection, status=status.HTTP_403_FORBIDDEN)
        team = Team.objects.filter(workspace=workspace, id=team_id).first()
        if team is None:
            return Response({"error": "Team not found"}, status=status.HTTP_404_NOT_FOUND)
        if "name" in request.data:
            name = _text(request.data.get("name"), TITLE_MAX_LENGTH)
            if name is None:
                return Response({"error": "name is required"}, status=status.HTTP_400_BAD_REQUEST)
            team.name = name
        if "description" in request.data:
            team.description = _description(request.data.get("description"))
        try:
            team.save()
        except IntegrityError:
            return Response({"error": "A team with this name already exists"}, status=status.HTTP_400_BAD_REQUEST)
        return Response(_team_row(team), status=status.HTTP_200_OK)

    @allow_permission(capability=Capability.TEAM_MANAGE, level="WORKSPACE")
    def delete(self, request, slug, team_id):
        workspace = Workspace.objects.get(slug=slug)
        rejection = teams_rejection(workspace)
        if rejection is not None:
            return Response(rejection, status=status.HTTP_403_FORBIDDEN)
        team = Team.objects.filter(workspace=workspace, id=team_id).first()
        if team is None:
            return Response({"error": "Team not found"}, status=status.HTTP_404_NOT_FOUND)
        team.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class WorkspaceTeamMembersEndpoint(BaseAPIView):
    """Add members to a team, or change their role. Members not listed are left as they are."""

    @allow_permission(capability=Capability.TEAM_MANAGE, level="WORKSPACE")
    def post(self, request, slug, team_id):
        workspace = Workspace.objects.get(slug=slug)
        rejection = teams_rejection(workspace)
        if rejection is not None:
            return Response(rejection, status=status.HTTP_403_FORBIDDEN)
        team = Team.objects.filter(workspace=workspace, id=team_id).first()
        if team is None:
            return Response({"error": "Team not found"}, status=status.HTTP_404_NOT_FOUND)
        pairs, error = _parse_members(workspace, request.data.get("members"))
        if error is not None:
            return Response({"error": error}, status=status.HTTP_400_BAD_REQUEST)
        for member_id, role in pairs:
            TeamMember.objects.update_or_create(team=team, member_id=member_id, defaults={"role": role})
        return Response(_team_row(team), status=status.HTTP_200_OK)


class WorkspaceTeamMemberDetailEndpoint(BaseAPIView):
    @allow_permission(capability=Capability.TEAM_MANAGE, level="WORKSPACE")
    def delete(self, request, slug, team_id, member_id):
        workspace = Workspace.objects.get(slug=slug)
        rejection = teams_rejection(workspace)
        if rejection is not None:
            return Response(rejection, status=status.HTTP_403_FORBIDDEN)
        team = Team.objects.filter(workspace=workspace, id=team_id).first()
        if team is None:
            return Response({"error": "Team not found"}, status=status.HTTP_404_NOT_FOUND)
        TeamMember.objects.filter(team=team, member_id=member_id).delete()
        return Response(_team_row(team), status=status.HTTP_200_OK)
