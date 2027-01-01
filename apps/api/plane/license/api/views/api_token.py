# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.db.models import Q

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.serializers import APITokenAdminSerializer, APITokenRevocationSerializer
from plane.app.views.base import BaseAPIView
from plane.db.models import APIToken, APITokenRevocation
from plane.license.api.permissions import InstanceAdminPermission
from plane.utils.api_token_access import revoke_everywhere


class InstanceApiTokenEndpoint(BaseAPIView):
    """Every personal API token on the instance."""

    permission_classes = [InstanceAdminPermission]

    def get(self, request):
        tokens = APIToken.objects.select_related("user__avatar_asset")

        search = request.query_params.get("search")
        if search:
            tokens = tokens.filter(
                Q(label__icontains=search) | Q(user__email__icontains=search) | Q(user__display_name__icontains=search)
            )

        return self.paginate(
            request=request,
            queryset=tokens,
            on_results=lambda rows: APITokenAdminSerializer(rows, many=True).data,
            default_per_page=50,
            max_per_page=100,
        )


class InstanceApiTokenRevokeEndpoint(BaseAPIView):
    permission_classes = [InstanceAdminPermission]

    def post(self, request, pk):
        token = APIToken.objects.get(pk=pk)
        revoke_everywhere(
            APIToken.objects.filter(pk=token.pk),
            reason=APITokenRevocation.Reason.ADMIN,
            revoked_by=request.user,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class InstanceApiTokenRevocationEndpoint(BaseAPIView):
    permission_classes = [InstanceAdminPermission]

    def get(self, request):
        return self.paginate(
            request=request,
            queryset=APITokenRevocation.objects.select_related(
                "workspace", "owner__avatar_asset", "revoked_by__avatar_asset"
            ),
            on_results=lambda rows: APITokenRevocationSerializer(rows, many=True).data,
            default_per_page=50,
            max_per_page=100,
        )
