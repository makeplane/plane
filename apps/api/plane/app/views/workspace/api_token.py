# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.db.models import Q

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.app.serializers import APITokenRevocationSerializer, WorkspaceAPITokenSerializer
from plane.app.views.base import BaseAPIView
from plane.db.models import APITokenRevocation, APITokenWorkspaceAccess
from plane.utils.api_token_access import revoke_in_workspace


class WorkspaceApiTokenEndpoint(BaseAPIView):
    """Personal API tokens that members have used in the workspace."""

    @allow_permission(allowed_roles=[ROLE.ADMIN], level="WORKSPACE")
    def get(self, request, slug):
        access = APITokenWorkspaceAccess.objects.filter(
            workspace__slug=slug, token__deleted_at__isnull=True, last_used__isnull=False
        ).select_related("token__user__avatar_asset")

        search = request.query_params.get("search")
        if search:
            access = access.filter(
                Q(token__label__icontains=search)
                | Q(token__user__email__icontains=search)
                | Q(token__user__display_name__icontains=search)
            )

        return self.paginate(
            request=request,
            queryset=access,
            on_results=lambda rows: WorkspaceAPITokenSerializer(rows, many=True).data,
            default_per_page=50,
            max_per_page=100,
        )


class WorkspaceApiTokenRevokeEndpoint(BaseAPIView):
    @allow_permission(allowed_roles=[ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug, pk):
        access = APITokenWorkspaceAccess.objects.select_related("workspace").get(
            workspace__slug=slug, token_id=pk, token__deleted_at__isnull=True, last_used__isnull=False
        )
        revoke_in_workspace(
            APITokenWorkspaceAccess.objects.filter(pk=access.pk),
            workspace=access.workspace,
            reason=APITokenRevocation.Reason.ADMIN,
            revoked_by=request.user,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class WorkspaceApiTokenRevocationEndpoint(BaseAPIView):
    @allow_permission(allowed_roles=[ROLE.ADMIN], level="WORKSPACE")
    def get(self, request, slug):
        return self.paginate(
            request=request,
            queryset=APITokenRevocation.objects.filter(workspace__slug=slug).select_related(
                "workspace", "owner__avatar_asset", "revoked_by__avatar_asset"
            ),
            on_results=lambda rows: APITokenRevocationSerializer(rows, many=True).data,
            default_per_page=50,
            max_per_page=100,
        )
