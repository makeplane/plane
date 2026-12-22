# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""God mode: the instance ceiling for the role access matrix (role-access-control design, Task 7)."""

# Django imports
from django.db import transaction

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.billing.api.views.admin_views import BillingAdminAPIView
from plane.db.models import InstanceAccessPolicy
from plane.db.models.project import ROLE
from plane.license.api.permissions import InstanceAdminPermission
from plane.utils.access_policy import CAPABILITIES, ROLES, baseline_allowed, parse_rows


def _matrix():
    """Every capability x role, with the ceiling in effect (stored row, or the baseline)."""
    stored = {
        (row.capability, row.role): row.allowed for row in InstanceAccessPolicy.objects.all()
    }
    return [
        {
            "capability": capability,
            "role": role,
            "allowed": stored.get((capability, role), baseline_allowed(capability, role)),
            "stored": (capability, role) in stored,
        }
        for capability in CAPABILITIES
        for role in ROLES
    ]


class InstanceAccessPolicyEndpoint(BillingAdminAPIView):
    """Read or set the instance ceiling. A workspace may only restrict below it.

    The Admin row is fixed: an instance admin always keeps the access they need to run the workspace.
    """

    permission_classes = [InstanceAdminPermission]

    def get(self, request):
        return Response({"rows": _matrix()}, status=status.HTTP_200_OK)

    def put(self, request):
        rows = request.data.get("rows") if isinstance(request.data, dict) else None
        parsed, error = parse_rows(rows)
        if error:
            return Response({"error": error}, status=status.HTTP_400_BAD_REQUEST)
        if any(role == ROLE.ADMIN.value and not allowed for _, role, allowed in parsed):
            return Response(
                {"error": "The admin role cannot be restricted at instance level."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            for capability, role, allowed in parsed:
                InstanceAccessPolicy.objects.update_or_create(
                    capability=capability, role=role, defaults={"allowed": allowed}
                )

        return Response({"rows": _matrix()}, status=status.HTTP_200_OK)
