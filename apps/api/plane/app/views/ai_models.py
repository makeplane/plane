# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The models a member may choose from, and the two switches a workspace's managers have."""

# Django imports
from django.core.exceptions import ValidationError

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.ai import access
from plane.app.permissions import ROLE, allow_permission
from plane.billing.services.entitlements import ai_features_rejection, has_feature
from plane.db.models import AIModelBlock, Workspace, WorkspaceMember
from plane.utils.access_policy import Capability
from plane.utils.project_roles import has_workspace_capability

from .base import BaseAPIView


def _find(queryset, **lookup):
    try:
        return queryset.filter(**lookup).first()
    except (ValueError, TypeError, ValidationError):
        return None


class WorkspaceAIModelsEndpoint(BaseAPIView):
    """What the caller may choose in a chat."""

    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        rejection = ai_features_rejection(workspace)
        if rejection is not None:
            return Response(rejection, status=status.HTTP_403_FORBIDDEN)
        return Response({"models": [access.public(m) for m in access.available(workspace, request.user)]})


class WorkspaceAIModelAccessEndpoint(BaseAPIView):
    def _gate(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        rejection = ai_features_rejection(workspace)
        if rejection is None and not has_feature(workspace, access.FLAG):
            rejection = {"error": "This feature is not part of your plan.", "code": "feature_not_in_plan"}
        if rejection is not None:
            return workspace, Response(rejection, status=status.HTTP_403_FORBIDDEN)
        if not has_workspace_capability(request.user, workspace, Capability.AI_QUOTA_MANAGE):
            return workspace, Response({"error": "You may not manage AI models."}, status=status.HTTP_403_FORBIDDEN)
        return workspace, None

    def _body(self, workspace) -> dict:
        blocked = {}
        for user_id, model_id in AIModelBlock.objects.filter(workspace=workspace).values_list("user_id", "model_id"):
            blocked.setdefault(user_id, []).append(str(model_id))
        members = (
            WorkspaceMember.objects.filter(
                workspace=workspace, is_active=True, member__is_bot=False, role__gte=ROLE.MEMBER.value
            )
            .select_related("member")
            .order_by("member__display_name")
        )
        everyone = set(blocked.get(None, []))
        return {
            "models": [{**access.public(m), "allowed": str(m.pk) not in everyone} for m in access.offered()],
            "members": [
                {
                    "id": str(row.member_id),
                    "name": row.member.display_name,
                    "email": row.member.email,
                    "blocked": blocked.get(row.member_id, []),
                }
                for row in members
            ],
        }

    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        workspace, refusal = self._gate(request, slug)
        return refusal or Response(self._body(workspace))

    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def patch(self, request, slug):
        workspace, refusal = self._gate(request, slug)
        if refusal:
            return refusal
        allowed = request.data.get("allowed")
        model = _find(access.offered(), pk=request.data.get("model"))
        if model is None or not isinstance(allowed, bool):
            return Response({"error": "A model and allowed are required."}, status=status.HTTP_400_BAD_REQUEST)
        member = request.data.get("member")
        user = None
        if member:
            row = _find(WorkspaceMember.objects.filter(workspace=workspace, is_active=True), member_id=member)
            if row is None:
                return Response({"error": "No such member."}, status=status.HTTP_400_BAD_REQUEST)
            user = row.member
        access.set_allowed(workspace, model, allowed, user=user)
        return Response(self._body(workspace))
