# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.db import IntegrityError, transaction

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from ..base import BaseAPIView
from plane.app.permissions import ROLE, allow_permission
from plane.billing.services.entitlements import member_hourly_rate_rejection, multi_currency_rate_rejection
from plane.db.models import MemberHourlyRate, Workspace, WorkspaceMember
from plane.utils.member_rates import is_workspace_admin, parse_rate, visible_rate_member_ids

FORBIDDEN = {"error": "You don't have the required permissions."}


def _row(rate):
    return {
        "id": str(rate.id),
        "member_id": str(rate.member_id),
        "amount": str(rate.amount),
        "currency": rate.currency,
        "effective_from": rate.effective_from.isoformat(),
    }


class WorkspaceMemberRateListEndpoint(BaseAPIView):
    """The rate history of every member whose pay the user may see."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        rejection = member_hourly_rate_rejection(workspace)
        if rejection is not None:
            return Response(rejection, status=status.HTTP_403_FORBIDDEN)
        visible = visible_rate_member_ids(request.user, workspace)
        if not visible:
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        rates = MemberHourlyRate.objects.filter(workspace=workspace, member_id__in=visible).order_by(
            "member_id", "-effective_from"
        )
        return Response(
            {
                "can_edit": is_workspace_admin(request.user, workspace),
                "multi_currency": multi_currency_rate_rejection(workspace) is None,
                "member_ids": sorted(str(member_id) for member_id in visible),
                "rates": [_row(rate) for rate in rates],
            },
            status=status.HTTP_200_OK,
        )


class WorkspaceMemberRateEndpoint(BaseAPIView):
    """Set and clear the hourly rate of one member. Workspace admins only."""

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug, member_id):
        """Set the rate that starts on a day, replacing the one of that currency already starting then."""
        workspace = Workspace.objects.get(slug=slug)
        rejection = member_hourly_rate_rejection(workspace)
        if rejection is not None:
            return Response(rejection, status=status.HTTP_403_FORBIDDEN)
        if not WorkspaceMember.objects.filter(
            workspace=workspace, member_id=member_id, is_active=True, member__is_bot=False
        ).exists():
            return Response({"error": "Workspace member not found"}, status=status.HTTP_404_NOT_FOUND)

        fields = parse_rate(request.data)
        day, currency = fields.pop("effective_from"), fields.pop("currency")
        try:
            with transaction.atomic():
                if multi_currency_rate_rejection(workspace) is not None:
                    # a member holds one rate at a time: what else starts that day is replaced
                    MemberHourlyRate.objects.filter(
                        workspace=workspace, member_id=member_id, effective_from=day
                    ).exclude(currency=currency).delete()
                rate, created = MemberHourlyRate.objects.update_or_create(
                    workspace=workspace,
                    member_id=member_id,
                    currency=currency,
                    effective_from=day,
                    defaults=fields,
                )
        except IntegrityError:
            return Response(
                {"error": "This rate was changed at the same time, try again"}, status=status.HTTP_409_CONFLICT
            )
        rate.refresh_from_db()
        return Response(_row(rate), status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

    # clearing stays possible when the plan no longer includes rates
    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def delete(self, request, slug, member_id, pk=None):
        """Remove one rate, or the member's whole history when no rate is named."""
        rates = MemberHourlyRate.objects.filter(workspace__slug=slug, member_id=member_id)
        if pk is not None:
            rates = rates.filter(pk=pk)
            if not rates.exists():
                return Response({"error": "Rate not found"}, status=status.HTTP_404_NOT_FOUND)
        rates.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
